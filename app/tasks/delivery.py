import asyncio
import base64
import hashlib
import hmac as hmac_lib
import json
import uuid
from datetime import datetime, timezone
from typing import Optional
import httpx
import redis.asyncio as aioredis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy.pool import NullPool
from sqlalchemy.engine.url import URL
from app.celery_app import celery_app
from app.config import settings
from app.modules.webhook_ingestion import repository
from app.modules.destinations.models import Destination
from app.modules.issues.service import create_issue_if_triggered
from app.core.mongodb.collections import (
    save_delivery_attempts_bulk,
    update_event_status,
)
from app.core.mongodb.client import get_celery_mongo_client



async def _get_cached_connections(redis: aioredis.Redis, source_id: int) -> Optional[list]:
    raw = await redis.get(f"conn_cache:{source_id}")
    return json.loads(raw) if raw else None


async def _set_cached_connections(redis: aioredis.Redis, source_id: int, data: list) -> None:
    await redis.set(f"conn_cache:{source_id}",
        json.dumps(data),
        ex=settings.CONNECTION_CACHE_TTL,
    )


async def invalidate_connections_cache(source_id: int) -> None:
    redis = aioredis.from_url(settings.REDIS_CACHE_URL, decode_responses=True)
    try:
        await redis.delete(f"conn_cache:{source_id}")
    finally:
        await redis.aclose()


def _get_nested(obj, dot_path):
    for key in dot_path.split("."):
        if not isinstance(obj, dict):
            return None
        obj = obj.get(key)
    return obj


async def _is_duplicate(conn, raw_body, payload, redis, provider_event_id=None):
    dedup = (conn.get("rules") or {}).get("deduplicate") or {}
    if not dedup.get("enabled", False):
        return False

    window_secs = int(dedup.get("window_value") or 1) * {
        "seconds": 1, "minutes": 60, "hours": 3600
    }.get(dedup.get("window_unit") or "minutes", 60)

    if provider_event_id:
        redis_key = f"dedup:conn:{conn['connection_id']}:evtid:{provider_event_id}"
        is_new = await redis.set(redis_key, "1", ex=window_secs, nx=True)
        return not is_new

    # Priority 2: fallback to payload fingerprint
    match_type = dedup.get("match_type", "all_event_data")
    fields = dedup.get("fields") or []
    if match_type == "specific_fields" and fields and isinstance(payload, dict):
        data = {f: _get_nested(payload, f) for f in fields}
        fingerprint = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
    else:
        fingerprint = hashlib.sha256(raw_body).hexdigest()

    redis_key = f"dedup:conn:{conn['connection_id']}:fp:{fingerprint}"
    is_new = await redis.set(redis_key, "1", ex=window_secs, nx=True)
    return not is_new


def _passes_filter(conn, payload, headers, query):
    filter_rule = (conn.get("rules") or {}).get("filter") or {}
    if not filter_rule.get("enabled", False):
        return True
    json_rules = filter_rule.get("json_rules") or {}
    if not json_rules:
        return True

    def _match(actual, expected):
        if isinstance(expected, dict):
            if "$gt"       in expected: return actual is not None and actual > expected["$gt"]
            if "$lt"       in expected: return actual is not None and actual < expected["$lt"]
            if "$contains" in expected: return expected["$contains"] in str(actual) if actual else False
            if "$exists"   in expected: return (actual is not None) == bool(expected["$exists"])
            if "$neq"      in expected: return actual != expected["$neq"]
        return actual == expected

    low_headers = {k.lower(): v for k, v in (headers or {}).items()}
    for dot_path, expected in (json_rules.get("body") or {}).items():
        if not _match(_get_nested(payload, dot_path) if isinstance(payload, dict) else None, expected):
            return False
    for key, expected in (json_rules.get("headers") or {}).items():
        if not _match(low_headers.get(key.lower()), expected):
            return False
    for key, expected in (json_rules.get("query") or {}).items():
        if not _match((query or {}).get(key), expected):
            return False
    return True


def _delay_seconds(conn):
    delay = (conn.get("rules") or {}).get("delay") or {}
    return int(delay.get("seconds") or 0) if delay.get("enabled") else 0


def _make_tenant_session(database_name: str):
    url = URL.create(
        drivername="mysql+aiomysql",
        username=settings.MYSQL_USER,
        password=settings.MYSQL_PASSWORD,
        host=settings.MYSQL_HOST,
        port=int(settings.MYSQL_PORT),
        database=database_name,
    )
    engine = create_async_engine(url, poolclass=NullPool)
    return async_sessionmaker(engine, expire_on_commit=False)


def _build_delivery_headers(auth_type: str, auth_config: dict, body_bytes: bytes) -> dict:
    headers   = {"Content-Type": "application/json"}
    auth_type = auth_type or "none"
    auth_config = auth_config or {}

    if auth_type == "basic_auth":
        creds = base64.b64encode(
            f"{auth_config.get('username', '')}:{auth_config.get('password', '')}".encode()
        ).decode()
        headers["Authorization"] = f"Basic {creds}"

    elif auth_type == "bearer_token":
        headers["Authorization"] = f"Bearer {auth_config.get('token', '')}"

    elif auth_type == "api_key":
        headers[auth_config.get("header", "X-Api-Key")] = auth_config.get("value", "")

    elif auth_type == "custom_header":
        if auth_config.get("header") and auth_config.get("value"):
            headers[auth_config["header"]] = auth_config["value"]

    elif auth_type == "hmac":
        algorithm  = auth_config.get("algorithm", "sha256")
        digest_map = {
            "sha256": hashlib.sha256,
            "sha1":   hashlib.sha1,
            "sha512": hashlib.sha512,
        }
        digest_fn = digest_map.get(algorithm, hashlib.sha256)
        sig = hmac_lib.new(
            auth_config.get("secret", "").encode(), body_bytes, digest_fn
        ).hexdigest()
        headers[auth_config.get("header", "X-Signature")] = f"{algorithm}={sig}"

    return headers


# ── Per-destination delivery (runs concurrently inside gather) ─────────────────

async def _deliver_one(
    client:     httpx.AsyncClient,
    conn:       dict,
    raw_body:   bytes,
    event_id:   str,
    source_id:  int,
) -> dict:
    """POST to one destination. Always returns an attempt record (never raises)."""
    auth_type      = conn["auth_type"]
    auth_config    = conn["auth_config"] or {}
    dest_url       = conn["destination_url"]
    delivery_hdrs  = _build_delivery_headers(auth_type, auth_config, raw_body)

    attempt_id  = str(uuid.uuid4())
    resp_status = resp_body = error_msg = None
    success     = False

    try:
        resp        = await client.post(dest_url, content=raw_body, headers=delivery_hdrs)
        resp_status = resp.status_code
        resp_body   = resp.text[:2000]
        success     = 200 <= resp_status < 300

    except httpx.TimeoutException:
        error_msg = "Request timed out"

    except httpx.RequestError as exc:
        error_msg = str(exc)

    return {
        "attempt_id":      attempt_id,
        "event_id":        event_id,
        "source_id":       source_id,
        "connection_id":   conn["connection_id"],
        "destination_id":  conn["destination_id"],
        "destination_url": dest_url,
        "request_headers": delivery_hdrs,
        "response_status": resp_status,
        "response_body":   resp_body,
        "success":         success,
        "attempted_at":    datetime.now(timezone.utc),
        "error_message":   error_msg,
    }


# ── Core async delivery logic ──────────────────────────────────────────────────

async def _async_deliver(
    event_id:      str,
    database_name: str,
    org_id:        int,
    source_id:     int,
    project_id:    int,
    raw_body_b64:  str,
    headers:       dict = {},
    query_params:  dict = {},
    provider_event_id: str | None = None,
) -> None:

    raw_body = base64.b64decode(raw_body_b64)
    try:
        payload_obj = json.loads(raw_body)
    except Exception:
        payload_obj = {}

    mongo_client = get_celery_mongo_client()
    redis = aioredis.from_url(settings.REDIS_CACHE_URL, decode_responses=True)
    try:
        # ── 1. Load connections (cache-first) ──────────────────────────────────
        connections = await _get_cached_connections(redis, source_id)
        if connections is None:
            session_factory = _make_tenant_session(database_name)
            async with session_factory() as db:
                connections = await repository.get_active_connections_with_destinations(db, source_id)
            if connections:
                await _set_cached_connections(redis, source_id, connections)

        if not connections:
            sf = _make_tenant_session(database_name)
            async with sf() as db:
                await create_issue_if_triggered(
                    db=db,
                    project_id=project_id,
                    issue_type="no_connections",
                    error_message="Source has no active connections to any destination",
                    response_status=None,
                    event_id=event_id,
                    source_id=source_id,
                    org_id=org_id,
                    database_name=database_name,
                )
            await update_event_status(event_id, "no_connections", org_id=org_id, project_id=project_id, client=mongo_client)
            return

        # ── 2. Deliver to ALL destinations in parallel ─────────────────────────
        limits = httpx.Limits(max_connections=100, max_keepalive_connections=20)
        async with httpx.AsyncClient(timeout=10.0, limits=limits) as client:
            async def _handle_one(conn):
                # Re-check destination is still active (covers retries after toggle)
                sf = _make_tenant_session(database_name)
                async with sf() as db:
                    result = await db.execute(
                        select(Destination.is_active).where(Destination.id == conn["destination_id"])
                    )
                    is_active = result.scalar_one_or_none()
                    if not is_active:
                        return None

                if await _is_duplicate(conn, raw_body, payload_obj, redis, provider_event_id):
                    return None

                # FIX: create_issue_if_triggered is now imported at top — no NameError
                if not _passes_filter(conn, payload_obj, headers, query_params):
                    sf = _make_tenant_session(database_name)
                    async with sf() as db:
                        await create_issue_if_triggered(
                            db=db,
                            project_id=project_id,
                            connection_id=conn["connection_id"],
                            issue_type="filtered",
                            error_message="Event was filtered out by connection filter rules",
                            response_status=None,
                            destination_url=conn["destination_url"],
                            connection_name=conn.get("connection_name", ""),
                            event_id=event_id,
                            source_id=source_id,
                            destination_id=conn["destination_id"],
                            org_id=org_id,
                            database_name=database_name,
                        )
                    return None

                delay = _delay_seconds(conn)
                if delay > 0:
                    await asyncio.sleep(delay)

                attempt = await _deliver_one(client, conn, raw_body, event_id, source_id)

                # ── Create/increment issue on delivery failure ─────────────────
                if attempt and not attempt["success"]:
                    issue_type = (
                        "destination_error"
                        if attempt["response_status"] and attempt["response_status"] >= 400
                        else "delivery_failure"
                    )
                    sf = _make_tenant_session(database_name)
                    async with sf() as db:
                        await create_issue_if_triggered(
                            db=db,
                            project_id=project_id,
                            connection_id=conn["connection_id"],
                            issue_type=issue_type,
                            error_message=attempt["error_message"] or f"HTTP {attempt['response_status']}",
                            response_status=attempt["response_status"],
                            destination_url=conn["destination_url"],
                            connection_name=conn.get("connection_name", ""),
                            event_id=event_id,
                            source_id=source_id,
                            destination_id=conn["destination_id"],
                            org_id=org_id,
                            database_name=database_name,
                        )

                return attempt

            results  = await asyncio.gather(*[_handle_one(c) for c in connections])
            attempts = [r for r in results if r is not None]

        # ── 3. Bulk-insert all attempt records ────────────────────────────────
        if attempts:
            await save_delivery_attempts_bulk(list(attempts), org_id=org_id, project_id=project_id, client=mongo_client)

        # ── 4. Update event status ────────────────────────────────────────────
        if not attempts:
            final_status = "filtered"
        elif any(a["success"] for a in attempts):
            final_status = "delivered"
        else:
            final_status = "failed"
        last_status_code = next((a["response_status"] for a in reversed(attempts) if a["response_status"]), None)
        await update_event_status(event_id, final_status, org_id=org_id, project_id=project_id, client=mongo_client, response_status=last_status_code)

    finally:
        mongo_client.close()
        await redis.aclose()


# ── Celery task ────────────────────────────────────────────────────────────────

@celery_app.task(
    bind=True,
    name="app.tasks.delivery.deliver_webhook",
    max_retries=3,
    default_retry_delay=10,
    acks_late=True,
    ignore_result=True,
)
def deliver_webhook(
    self,
    event_id:      str,
    database_name: str,
    org_id:        int,
    source_id:     int,
    project_id:    int,
    raw_body_b64:  str,
    headers:       dict = {},
    query_params:  dict = {},
    provider_event_id: str | None = None,
) -> None:
    try:
        asyncio.run(
            _async_deliver(
                event_id=event_id,
                database_name=database_name,
                org_id=org_id,
                source_id=source_id,
                project_id=project_id,
                raw_body_b64=raw_body_b64,
                headers=headers,
                query_params=query_params,
                provider_event_id=provider_event_id,
            )
        )
    except Exception as exc:
        # Exponential backoff: 10s, 20s, 40s
        raise self.retry(exc=exc, countdown=10 * (2 ** self.request.retries))