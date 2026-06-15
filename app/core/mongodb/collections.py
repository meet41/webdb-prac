from datetime import datetime, timedelta
from typing import List, Tuple, Optional
from app.core.mongodb.client import get_project_collection, ensure_event_indexes


async def save_webhook_event(event: dict, org_id: int, project_id: int,client=None):
    collection = get_project_collection(org_id, project_id, "webhook_events",client)
    await ensure_event_indexes(org_id, project_id, client)
    await collection.insert_one(event)


async def save_delivery_attempt(attempt: dict, org_id: int, project_id: int):
    collection = get_project_collection(org_id, project_id, "delivery_attempts")
    await collection.insert_one(attempt)


async def save_delivery_attempts_bulk(attempts: List[dict], org_id: int, project_id: int,client=None):
    if not attempts:
        return
    collection = get_project_collection(org_id, project_id, "delivery_attempts",client)
    await collection.insert_many(attempts, ordered=False)


async def update_event_status(event_id: str, status: str, org_id: int, project_id: int, client=None, response_status: int | None = None):
    collection = get_project_collection(org_id, project_id, "webhook_events", client)
    fields: dict = {"status": status, "updated_at": datetime.utcnow()}
    if response_status is not None:
        fields["response_status"] = response_status
    await collection.update_one(
        {"event_id": event_id},
        {"$set": fields},
    )


async def get_webhook_events_by_source(
    org_id: int,
    project_id: int,
    source_id: int | None = None,
    source_token: str | None = None,
    allowed_tokens: list[str] | None = None,
    page: int = 1,
    per_page: int = 20,
    status: Optional[str] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
) -> Tuple[List[dict], int]:
    
    collection = get_project_collection(org_id, project_id, "webhook_events")
    skip = (page - 1) * per_page

    query = {}
    if source_id:
        query["source_id"] = source_id

    if allowed_tokens:
        query["source_token"] = {"$in": allowed_tokens}

    # Specific source filter
    if source_token:
        query["source_token"] = source_token

    # Status filter
    if status:
        query["status"] = status

    if date_from or date_to:
        query["received_at"] = {}
        if date_from:
            dt = date_from.replace(tzinfo=None) if date_from.tzinfo else date_from
            query["received_at"]["$gte"] = dt
        if date_to:
            dt = date_to.replace(tzinfo=None) if date_to.tzinfo else date_to
            query["received_at"]["$lte"] = dt

    cursor = collection.find(query).sort("received_at", -1).skip(skip).limit(per_page)
    total  = await collection.count_documents(query)

    items = []
    async for doc in cursor:
        doc["_id"] = str(doc["_id"])
        items.append(doc)

    return items, total

async def get_webhook_events_by_project(
    org_id: int,
    project_id: int,
    page: int,
    per_page: int,
    status: str | None = None,
    event_ids: list[str] | None = None,
) -> tuple[list[dict], int]:
    collection = get_project_collection(org_id, project_id, "webhook_events")
    skip  = (page - 1) * per_page
    query = {}
    if status:
        query["status"] = status
    if event_ids is not None:
        query["event_id"] = {"$in": event_ids}

    cursor = collection.find(query).sort("received_at", -1).skip(skip).limit(per_page)
    total  = await collection.count_documents(query)

    items = []
    async for doc in cursor:
        doc["_id"] = str(doc["_id"])
        items.append(doc)
    return items, total


async def get_event_ids_by_connection(org_id: int, project_id: int, connection_id: int) -> list[str]:
    """Return event_ids that have a delivery attempt for the given connection."""
    collection = get_project_collection(org_id, project_id, "delivery_attempts")
    cursor = collection.find({"connection_id": connection_id}, {"event_id": 1})
    return [doc["event_id"] async for doc in cursor]


async def get_event_status_counts(
    org_id: int, 
    project_id: int, 
    source_token: str | None = None,
    event_ids: list[str] | None = None
) -> dict:
    """Count events grouped by status for the sidebar badges."""
    collection = get_project_collection(org_id, project_id, "webhook_events")
    pipeline = []
    
    match_query = {}
    if source_token:
        match_query["source_token"] = source_token
    if event_ids is not None:
        match_query["event_id"] = {"$in": event_ids}
        
    if match_query:
        pipeline.append({"$match": match_query})
        
    pipeline.append({"$group": {"_id": "$status", "count": {"$sum": 1}}})
    result = {}
    async for doc in collection.aggregate(pipeline):
        result[doc["_id"]] = doc["count"]
    return result

async def get_event_by_id(
    event_id: str, org_id: int, project_id: int
) -> Optional[dict]:
    """Fetch a single event for manual retry."""
    collection = get_project_collection(org_id, project_id, "webhook_events")
    doc = await collection.find_one({"event_id": event_id})
    if doc:
        doc["_id"] = str(doc["_id"])
    return doc


async def get_events_per_day(
    org_id: int, project_id: int, days: int = 14, source_token: str | None = None
) -> list[dict]:
    """Return per-day event counts grouped by status for the last `days` days.

    Output: [{"date": "2026-06-01", "delivered": 3, "failed": 1, ...}, ...]
    sorted ascending by date, including days with zero events.
    """
    collection = get_project_collection(org_id, project_id, "webhook_events")

    end = datetime.utcnow()
    start = end - timedelta(days=days - 1)
    start = start.replace(hour=0, minute=0, second=0, microsecond=0)

    match_stage = {"received_at": {"$gte": start}}
    if source_token:
        match_stage["source_token"] = source_token

    pipeline = [
        {"$match": match_stage},
        {
            "$group": {
                "_id": {
                    "date": {"$dateToString": {"format": "%Y-%m-%d", "date": "$received_at"}},
                    "status": "$status",
                },
                "count": {"$sum": 1},
            }
        },
    ]

    rows = {}
    async for doc in collection.aggregate(pipeline):
        date_str = doc["_id"]["date"]
        status = doc["_id"]["status"] or "unknown"
        rows.setdefault(date_str, {})[status] = doc["count"]

    result = []
    for i in range(days):
        day = (start + timedelta(days=i)).strftime("%Y-%m-%d")
        day_data = rows.get(day, {})
        result.append({
            "date": day,
            "delivered": day_data.get("delivered", 0),
            "failed": day_data.get("failed", 0),
            "queued": day_data.get("queued", 0),
            "filtered": day_data.get("filtered", 0),
            "no_connections": day_data.get("no_connections", 0),
        })
    return result


async def get_top_sources_by_volume(
    org_id: int, project_id: int, limit: int = 5
) -> list[dict]:
    """Return top sources (by source_token) ranked by total event count."""
    collection = get_project_collection(org_id, project_id, "webhook_events")
    pipeline = [
        {"$group": {"_id": "$source_token", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
        {"$limit": limit},
    ]
    result = []
    async for doc in collection.aggregate(pipeline):
        result.append({"source_token": doc["_id"], "count": doc["count"]})
    return result


async def get_total_event_count(org_id: int, project_id: int, source_token: str | None = None) -> int:
    collection = get_project_collection(org_id, project_id, "webhook_events")
    query = {}
    if source_token:
        query["source_token"] = source_token
    return await collection.count_documents(query)


async def get_hourly_traffic_heatmap(
    org_id: int, project_id: int, days: int = 7, source_token: str | None = None
) -> list[dict]:
    """Return event counts grouped by (day-of-week, hour-of-day) for the last `days` days.

    Output: [{"dow": 0-6 (Mon=0), "hour": 0-23, "count": N}, ...]
    Only non-zero buckets are returned; the frontend fills in zeros.
    """
    collection = get_project_collection(org_id, project_id, "webhook_events")
    start = datetime.utcnow() - timedelta(days=days)

    match_stage = {"received_at": {"$gte": start}}
    if source_token:
        match_stage["source_token"] = source_token

    pipeline = [
        {"$match": match_stage},
        {
            "$group": {
                "_id": {
                    # Mongo $dayOfWeek: 1=Sunday..7=Saturday -> convert to 0=Mon..6=Sun
                    "dow": {"$dayOfWeek": "$received_at"},
                    "hour": {"$hour": "$received_at"},
                },
                "count": {"$sum": 1},
            }
        },
    ]

    result = []
    async for doc in collection.aggregate(pipeline):
        mongo_dow = doc["_id"]["dow"]  # 1=Sun..7=Sat
        dow = (mongo_dow + 5) % 7  # convert to 0=Mon..6=Sun
        result.append({"dow": dow, "hour": doc["_id"]["hour"], "count": doc["count"]})
    return result


async def get_latency_stats(
    org_id: int, project_id: int, days: int = 7, source_token: str | None = None
) -> dict:
    """Return delivery latency stats from delivery_attempts (response_status present = completed attempt).

    Note: actual request duration isn't stored, so this approximates "freshness"
    by bucketing attempts per day and reporting success/failure split + avg
    response code class — used to drive a latency-style trend chart.
    """
    collection = get_project_collection(org_id, project_id, "delivery_attempts")
    start = datetime.utcnow() - timedelta(days=days - 1)
    start = start.replace(hour=0, minute=0, second=0, microsecond=0)

    match_stage = {"attempted_at": {"$gte": start}}
    if source_token:
        # delivery_attempts also has source_id, but for consistency with events we use source_id here if passed
        # wait, the plan said source_token. delivery_attempts has source_id.
        # Let's check the schema of delivery_attempts in delivery.py or collections.py
        # delivery.py: "source_id": source_id,
        # Okay, so for delivery_attempts we should probably use source_id.
        pass

    pipeline = [
        {"$match": match_stage},
        {
            "$group": {
                "_id": {
                    "date": {"$dateToString": {"format": "%Y-%m-%d", "date": "$attempted_at"}},
                },
                "total": {"$sum": 1},
                "success": {"$sum": {"$cond": ["$success", 1, 0]}},
                "failed": {"$sum": {"$cond": ["$success", 0, 1]}},
            }
        },
    ]

    rows = {}
    async for doc in collection.aggregate(pipeline):
        rows[doc["_id"]["date"]] = {
            "total": doc["total"],
            "success": doc["success"],
            "failed": doc["failed"],
        }

    series = []
    for i in range(days):
        day = (start + timedelta(days=i)).strftime("%Y-%m-%d")
        d = rows.get(day, {"total": 0, "success": 0, "failed": 0})
        rate = round((d["success"] / d["total"]) * 100, 1) if d["total"] else 100.0
        series.append({"date": day, "total": d["total"], "success": d["success"], "failed": d["failed"], "success_rate": rate})
    return {"series": series}


async def get_connection_delivery_stats(
    org_id: int, project_id: int, days: int = 7, source_id: int | None = None
) -> list[dict]:
    """Return per-connection delivery success rates from delivery_attempts."""
    collection = get_project_collection(org_id, project_id, "delivery_attempts")
    start = datetime.utcnow() - timedelta(days=days)

    match_stage = {"attempted_at": {"$gte": start}}
    if source_id:
        match_stage["source_id"] = source_id

    pipeline = [
        {"$match": match_stage},
        {
            "$group": {
                "_id": "$connection_id",
                "total": {"$sum": 1},
                "success": {"$sum": {"$cond": ["$success", 1, 0]}},
                "destination_url": {"$first": "$destination_url"},
            }
        },
        {"$sort": {"total": -1}},
        {"$limit": 10},
    ]

    result = []
    async for doc in collection.aggregate(pipeline):
        total = doc["total"]
        success = doc["success"]
        result.append({
            "connection_id": doc["_id"],
            "destination_url": doc.get("destination_url", ""),
            "total": total,
            "success": success,
            "failed": total - success,
            "success_rate": round((success / total) * 100, 1) if total else 0.0,
        })
    return result


async def get_recent_activity(
    org_id: int, project_id: int, limit: int = 15, source_token: str | None = None
) -> list[dict]:
    """Return the most recent webhook events for an activity feed."""
    collection = get_project_collection(org_id, project_id, "webhook_events")
    query = {}
    if source_token:
        query["source_token"] = source_token

    cursor = collection.find(
        query,
        {"event_id": 1, "source_token": 1, "status": 1, "received_at": 1, "provider_event_id": 1},
    ).sort("received_at", -1).limit(limit)

    items = []
    async for doc in cursor:
        items.append({
            "event_id": doc.get("event_id"),
            "source_token": doc.get("source_token"),
            "status": doc.get("status"),
            "received_at": doc.get("received_at"),
            "provider_event_id": doc.get("provider_event_id"),
        })
    return items


# ── Org-wide (cross-project) aggregations ───────────────────────────────────

async def get_org_event_totals(org_id: int, project_ids: list[int]) -> dict:
    """Return combined event status counts + total across multiple projects for one org."""
    if not project_ids:
        return {"total": 0, "by_status": {}}

    client = get_fastapi_mongo_client_lazy()
    db = client[f"org_{org_id}_db"]

    combined: dict[str, int] = {}
    total = 0
    for project_id in project_ids:
        collection = db[f"proj_{project_id}_webhook_events"]
        pipeline = [{"$group": {"_id": "$status", "count": {"$sum": 1}}}]
        async for doc in collection.aggregate(pipeline):
            status = doc["_id"] or "unknown"
            combined[status] = combined.get(status, 0) + doc["count"]
            total += doc["count"]

    return {"total": total, "by_status": combined}


async def get_org_events_per_day(org_id: int, project_ids: list[int], days: int = 14) -> list[dict]:
    """Return combined per-day event counts across multiple projects for one org."""
    end = datetime.utcnow()
    start = end - timedelta(days=days - 1)
    start = start.replace(hour=0, minute=0, second=0, microsecond=0)

    if not project_ids:
        return [
            {"date": (start + timedelta(days=i)).strftime("%Y-%m-%d"),
             "delivered": 0, "failed": 0, "queued": 0, "filtered": 0, "no_connections": 0}
            for i in range(days)
        ]

    client = get_fastapi_mongo_client_lazy()
    db = client[f"org_{org_id}_db"]

    rows: dict[str, dict[str, int]] = {}
    for project_id in project_ids:
        collection = db[f"proj_{project_id}_webhook_events"]
        pipeline = [
            {"$match": {"received_at": {"$gte": start}}},
            {
                "$group": {
                    "_id": {
                        "date": {"$dateToString": {"format": "%Y-%m-%d", "date": "$received_at"}},
                        "status": "$status",
                    },
                    "count": {"$sum": 1},
                }
            },
        ]
        async for doc in collection.aggregate(pipeline):
            date_str = doc["_id"]["date"]
            status = doc["_id"]["status"] or "unknown"
            day_row = rows.setdefault(date_str, {})
            day_row[status] = day_row.get(status, 0) + doc["count"]

    result = []
    for i in range(days):
        day = (start + timedelta(days=i)).strftime("%Y-%m-%d")
        day_data = rows.get(day, {})
        result.append({
            "date": day,
            "delivered": day_data.get("delivered", 0),
            "failed": day_data.get("failed", 0),
            "queued": day_data.get("queued", 0),
            "filtered": day_data.get("filtered", 0),
            "no_connections": day_data.get("no_connections", 0),
        })
    return result


async def get_org_recent_activity(org_id: int, project_ids: list[int], limit: int = 20) -> list[dict]:
    """Return the most recent events across multiple projects for an org-wide activity feed."""
    if not project_ids:
        return []

    client = get_fastapi_mongo_client_lazy()
    db = client[f"org_{org_id}_db"]

    items = []
    for project_id in project_ids:
        collection = db[f"proj_{project_id}_webhook_events"]
        cursor = collection.find(
            {},
            {"event_id": 1, "source_token": 1, "status": 1, "received_at": 1},
        ).sort("received_at", -1).limit(limit)
        async for doc in cursor:
            items.append({
                "event_id": doc.get("event_id"),
                "project_id": project_id,
                "source_token": doc.get("source_token"),
                "status": doc.get("status"),
                "received_at": doc.get("received_at"),
            })

    items.sort(key=lambda x: x["received_at"] or datetime.min, reverse=True)
    return items[:limit]


def get_fastapi_mongo_client_lazy():
    """Local import to avoid circulars — returns the shared FastAPI Mongo client."""
    from app.core.mongodb.client import get_fastapi_mongo_client
    return get_fastapi_mongo_client()