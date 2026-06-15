from fastapi import HTTPException
from app.core.mongodb.collections import get_event_by_id, get_webhook_events_by_source
from app.tasks.delivery import deliver_webhook
from app.config import settings


def _ingest_queue(source_id: int) -> str:
    return f"ingest_{source_id % settings.INGEST_QUEUE_SHARDS}"


async def retry_event(org_id: int, project_id: int, source_id: int, event_id: str) -> dict:
    event = await get_event_by_id(event_id, org_id, project_id)
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    if event.get("source_id") != source_id:
        raise HTTPException(status_code=403, detail="Event does not belong to this source")
    if event.get("status") == "delivered":
        raise HTTPException(status_code=400, detail="Event already delivered successfully")
    raw_body_b64 = event.get("raw_body_b64")
    if not raw_body_b64:
        raise HTTPException(status_code=400, detail="Event has no raw body stored — cannot retry")

    deliver_webhook.apply_async(
        kwargs=dict(
            event_id=event["event_id"],
            database_name=event["database_name"],
            org_id=org_id,
            source_id=source_id,
            project_id=project_id,
            raw_body_b64=raw_body_b64,
            headers=event.get("headers") or {},
            query_params=event.get("query_params") or {},
            provider_event_id=event.get("provider_event_id"),
        ),
        queue=_ingest_queue(source_id),
        ignore_result=True,
    )
    return {"event_id": event_id, "status": "retry_queued", "message": "Event re-queued for delivery"}


async def bulk_retry_events(org_id: int, project_id: int, source_id: int, event_ids: list[str]) -> dict:
    queued = []
    skipped = []

    for event_id in event_ids:
        event = await get_event_by_id(event_id, org_id, project_id)
        if not event:
            skipped.append({"event_id": event_id, "reason": "not found"})
            continue
        if event.get("source_id") != source_id:
            skipped.append({"event_id": event_id, "reason": "source mismatch"})
            continue
        if event.get("status") == "delivered":
            skipped.append({"event_id": event_id, "reason": "already delivered"})
            continue
        if not event.get("raw_body_b64"):
            skipped.append({"event_id": event_id, "reason": "no raw body stored"})
            continue

        deliver_webhook.apply_async(
            kwargs=dict(
                event_id=event["event_id"],
                database_name=event["database_name"],
                org_id=org_id,
                source_id=source_id,
                project_id=project_id,
                raw_body_b64=event["raw_body_b64"],
                headers=event.get("headers") or {},
                query_params=event.get("query_params") or {},
                provider_event_id=event.get("provider_event_id"),
            ),
            queue=_ingest_queue(source_id),
            ignore_result=True,
        )
        queued.append(event_id)

    return {
        "queued": queued,
        "queued_count": len(queued),
        "skipped": skipped,
        "skipped_count": len(skipped),
    }