import secrets
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import HTTPException
from app.modules.sources import repository
from app.modules.webhook_ingestion.cache import invalidate_source_cache
from datetime import datetime, timezone
from app.core.redis_client import get_async_redis

INGEST_BASE_URL = "http://localhost:8001/ingest"

_SENSITIVE_KEYS = {"secret", "password", "token", "value"}


def _mask_auth_config(auth_config: dict | None):
    if not auth_config:
        return auth_config
    return {k: ("****" if k in _SENSITIVE_KEYS else v) for k, v in auth_config.items()}


def source_response_generation(source, conn_count: int = 0, req_count: int = 0):
    return {
        "id":            source.id,
        "project_id":    source.project_id,
        "source_name":   source.source_name,
        "source_token":  source.source_token,
        "ingestion_url": f"{INGEST_BASE_URL}/{source.source_token}",
        "description":   source.description,
        "auth_type":     source.auth_type,
        "auth_config":   _mask_auth_config(source.auth_config),
        "is_active":     source.is_active,
        "created_by":    source.created_by,
        "created_at":    source.created_at,
        "connection_count": conn_count,  
        "request_count": req_count,   
        "event_id_path": source.event_id_path,   
    }


async def source_create(db: AsyncSession, project_id: int, user_id: int, source_data, org_db_name: str):
    project = await repository.get_project_by_id(db, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    source = await repository.create_source(
        db,
        project_id=project_id,
        source_name=source_data.source_name,
        source_token=f"{org_db_name}__{secrets.token_urlsafe(8)}",
        description=source_data.description,
        auth_type=source_data.auth_type,
        auth_config=source_data.auth_config,
        created_by=user_id,
        event_id_path=source_data.event_id_path,
    )
    return source_response_generation(source)


async def update_source(db: AsyncSession, project_id: int, source_id: int, user_id: int, payload):
    source = await repository.get_source_by_id(db, source_id, project_id)
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    updated_data = payload.model_dump(exclude_unset=True)
    if not updated_data:
        raise HTTPException(status_code=400, detail="No fields given for update")
    source = await repository.update_source(db, source, updated_data)
    await invalidate_source_cache(source.source_token)
    return source_response_generation(source)


async def source_list(db: AsyncSession, project_id: int, user_id: int,page: int = 1, per_page: int = 10, is_active: bool | None = None):
    project = await repository.get_project_by_id(db, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    org_id = project.organization_id

    rows = await repository.list_sources_with_counts(db, project_id, page, per_page, is_active)
    total = await repository.count_sources(db, project_id, is_active)
    req_counts = []
    try:
        redis = get_async_redis()
        today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        keys = [f"stats:req:org_{org_id}:source_{row[0].id}:{today_str}" for row in rows]
        if keys:
            raw_counts = await redis.mget(keys)
            req_counts = [int(c) if c else 0 for c in raw_counts]
    except Exception:
        req_counts = []

    items = []
    for i, (source_obj, conn_count) in enumerate(rows):
        req_count = req_counts[i] if req_counts else 0
        items.append(source_response_generation(source_obj, conn_count, req_count))

    return {
        "items":    items,
        "total":    total,
        "page":     page,
        "per_page": per_page,
    }


async def source_delete(db: AsyncSession, project_id: int, source_id: int, user_id: int):
    source = await repository.get_source_by_id(db, source_id, project_id)
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")

    await invalidate_source_cache(source.source_token)
    await repository.delete_source(db, source)
    return {"message": "Source deleted successfully"}


async def get_single_source(db: AsyncSession, project_id: int, source_id: int, user_id: int):
    source = await repository.get_source_by_id(db, source_id, project_id)
    # source_token = source.source_token
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    return source_response_generation(source)


async def source_toggle(db: AsyncSession, project_id: int, source_id: int, user_id: int):
    source = await repository.get_source_by_id(db, source_id, project_id)
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")

    source = await repository.toggle_source(db, source)
    await invalidate_source_cache(source.source_token)
    return {
        "is_active": source.is_active,
        "message":   "Source Resumed" if source.is_active else "Source Paused",
    }