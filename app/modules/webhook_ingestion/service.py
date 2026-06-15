import base64
import uuid
from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession
from app.config import settings
from app.modules.webhook_ingestion.source_resolver import resolve_source
from app.modules.webhook_ingestion.request_parser import parse_request
from app.modules.webhook_ingestion.validators import validate_source_auth
from app.tasks.ingest_processor import process_ingest_event


def _get_nested(obj, dot_path):
    for key in dot_path.split("."):
        if not isinstance(obj, dict):
            return None
        obj = obj.get(key)
    return obj

async def ingest_webhook(request: Request, source_token: str, db: AsyncSession):
    
    source = await resolve_source(db, source_token)
    headers, raw_body, payload = await parse_request(request)
    await validate_source_auth(request, source, raw_body)

    # Extract provider event ID from source config
    provider_event_id = None
    if source.event_id_path:
        location, _, field = source.event_id_path.partition(".")
        if location == "headers":
            provider_event_id = dict(headers).get(field.lower())
        elif location == "body" and isinstance(payload, dict):
            provider_event_id = _get_nested(payload, field)

    event_id     = str(uuid.uuid4())
    raw_body_b64 = base64.b64encode(raw_body).decode()
    query_params = dict(request.query_params)

    process_ingest_event.apply_async(
        kwargs=dict(
            event_id=event_id,
            source_id=source.source_id,
            source_token=source_token,
            project_id=source.project_id,
            org_id=source.org_id,
            database_name=source.database_name,
            headers=dict(headers),
            query_params=query_params,
            payload=payload,
            raw_body_b64=raw_body_b64,
            provider_event_id=provider_event_id,  # NEW
        ),
        queue=f"ingest_{source.source_id % settings.INGEST_QUEUE_SHARDS}",
        ignore_result=True,
    )
    return {
        "event_id": event_id,
        "status":   "queued",
        "message":  "Webhook received. Delivery is in progress.",
    }