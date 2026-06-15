import asyncio
from datetime import datetime, timezone
from app.celery_app import celery_app
from app.config import settings
from app.core.mongodb.collections import save_webhook_event
import redis.asyncio as aioredis
from app.core.mongodb.client import get_celery_mongo_client
from app.tasks.delivery import deliver_webhook


def ingest_queue(source_id: int) -> str:
    return f"ingest_{source_id % settings.INGEST_QUEUE_SHARDS}"


async def async_process(
    event_id:      str,
    source_id:     int,
    source_token:  str,
    project_id:    int,
    org_id:        int,
    database_name: str,
    headers:       dict,
    query_params:  dict,
    payload:       object,
    raw_body_b64:  str,
    provider_event_id: str | None = None,
) -> None:
    mongo_client = get_celery_mongo_client()
    redis = aioredis.from_url(settings.REDIS_CACHE_URL, decode_responses=True)
    try:
        # FIX: removed leftover debug print("STEP 1")
        await save_webhook_event(
            {
                "event_id":          event_id,
                "source_id":         source_id,
                "source_token":      source_token,
                "project_id":        project_id,
                "org_id":            org_id,
                "database_name":     database_name,
                "headers":           headers,
                "payload":           payload,
                "raw_body_b64":      raw_body_b64,
                "received_at":       datetime.now(timezone.utc),
                "status":            "queued",
                "provider_event_id": provider_event_id,
            },
            org_id=org_id,
            project_id=project_id,
            client=mongo_client,
        )

        try:
            today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            today_key = f"stats:req:org_{org_id}:source_{source_id}:{today_str}"
            await redis.incr(today_key)
            await redis.expire(today_key, 172800)
        except Exception as e:
            print(f"Redis stats error: {e}")

        deliver_webhook.apply_async(
            kwargs=dict(
                event_id=event_id,
                database_name=database_name,
                org_id=org_id,
                source_id=source_id,
                project_id=project_id,
                raw_body_b64=raw_body_b64,
                headers=headers,
                query_params=query_params,
                provider_event_id=provider_event_id,
            ),
            queue=ingest_queue(source_id),
            ignore_result=True,
        )
    finally:
        mongo_client.close()
        await redis.aclose()


@celery_app.task(
    bind=True,
    name="app.tasks.ingest_processor.process_ingest_event",
    max_retries=5,
    default_retry_delay=2,
    acks_late=True,
    ignore_result=True,
)
def process_ingest_event(
    self,
    event_id:      str,
    source_id:     int,
    source_token:  str,
    project_id:    int,
    org_id:        int,
    database_name: str,
    headers:       dict,
    query_params:  dict,
    payload:       object,
    raw_body_b64:  str,
    provider_event_id: str | None = None,
) -> None:
    try:
        asyncio.run(
            async_process(
                event_id=event_id,
                source_id=source_id,
                source_token=source_token,
                project_id=project_id,
                org_id=org_id,
                database_name=database_name,
                headers=headers,
                query_params=query_params,
                payload=payload,
                raw_body_b64=raw_body_b64,
                provider_event_id=provider_event_id,
            )
        )
    except Exception as exc:
        # Exponential backoff: 2^0=1s, 2^1=2s, 2^2=4s ...
        raise self.retry(exc=exc, countdown=2 ** self.request.retries)