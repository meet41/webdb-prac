from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import HTTPException
from app.modules.webhook_ingestion import repository
from app.modules.webhook_ingestion.cache import (
    CachedSource,
    get_cached_source,
    set_cached_source,
)
from app.core.db.tenant_db import get_tenant_async_session


async def resolve_source(db: AsyncSession, source_token: str) -> CachedSource:

    cached = await get_cached_source(source_token)
    if cached:
        if not cached.is_active:
            raise HTTPException(status_code=404, detail="Source not found or inactive")
        return cached
    
    if "__" not in source_token:
        raise HTTPException(status_code=400, detail="Invalid source token format")

    database_name, _ = source_token.split("__", 1)

    org = await repository.get_org_by_database_name(db, database_name)
    if not org:
        raise HTTPException(status_code=404,detail="Organization not found for this source token")


    async with get_tenant_async_session(database_name) as tenant_db:
        source = await repository.get_active_source_by_token(tenant_db, source_token)
        if not source:
            raise HTTPException(status_code=404, detail="Source not found or inactive")

        cached_source = CachedSource(
            source_id=source.id,
            project_id=source.project_id,
            org_id=org.id,           
            database_name=database_name,
            auth_type=source.auth_type,
            auth_config=source.auth_config,
            is_active=source.is_active,
            event_id_path=source.event_id_path,
        )


    await set_cached_source(source_token, cached_source)
    return cached_source