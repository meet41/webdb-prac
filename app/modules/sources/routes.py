from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.dependencies import get_current_user, get_tenant_db_for_project, get_org_for_user
from app.modules.sources.schemas import CreateSource, UpdateSource, ResponseOfSource, SourcePaginate, SourceToggleResponse,BulkRetryPayload
from app.modules.sources.service import (
    source_create, source_delete, source_list,
    update_source, source_toggle, get_single_source,
)
from app.core.mongodb.collections import get_webhook_events_by_source, get_event_by_id, get_event_ids_by_connection
from app.modules.organizations.models import Organizations
from app.modules.sources.retry import retry_event, bulk_retry_events
from app.core.mongodb.collections import get_webhook_events_by_project, get_event_status_counts


router = APIRouter(prefix="/projects/{project_id}/sources", tags=["Sources"])

@router.post("", response_model=ResponseOfSource, status_code=201)
async def source_create_route(
    project_id: int,
    payload: CreateSource,
    db: AsyncSession = Depends(get_tenant_db_for_project),
    org: Organizations = Depends(get_org_for_user),
    current_user: int = Depends(get_current_user)
):
    return await source_create(
        db=db,
        project_id=project_id,
        user_id=current_user,
        source_data=payload,
        org_db_name=org.database_name
    )


@router.get("", response_model=SourcePaginate)
async def list_sources_route(project_id: int,page: int = Query(1, ge=1),per_page: int = Query(10, le=500),is_active: bool | None = None,db: AsyncSession = Depends(get_tenant_db_for_project),current_user: int = Depends(get_current_user)):
    return await source_list(db=db, project_id=project_id, user_id=current_user,page=page, per_page=per_page, is_active=is_active)

@router.get("/events/data", tags=["Events"])   # note: no {source_id}
async def get_project_events(
    project_id: int,
    page: int = Query(1, ge=1),
    per_page: int = Query(20, le=100),
    status: str | None = None,
    connection_id: int | None = None,
    current_user: int = Depends(get_current_user),
    org: Organizations = Depends(get_org_for_user),
):
    if not current_user:
        raise HTTPException(status_code=401, detail="Not authenticated")

    # If filtering by connection, first get matching event_ids from delivery_attempts
    event_ids: list[str] | None = None
    if connection_id is not None:
        event_ids = await get_event_ids_by_connection(org_id=org.id, project_id=project_id, connection_id=connection_id)

    items, total = await get_webhook_events_by_project(
        org_id=org.id,
        project_id=project_id,
        page=page,
        per_page=per_page,
        status=status,
        event_ids=event_ids,
    )
    return {"items": items, "total": total, "page": page, "per_page": per_page}


@router.get("/events/{event_id}", tags=["Events"])
async def get_single_event(
    project_id: int,
    event_id: str,
    current_user: int = Depends(get_current_user),
    org: Organizations = Depends(get_org_for_user),
):
    if not current_user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    doc = await get_event_by_id(event_id=event_id, org_id=org.id, project_id=project_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Event not found")
    return doc


@router.get("/events/counts", tags=["Events"])
async def get_project_event_counts(
    project_id: int,
    connection_id: int | None = Query(None),
    current_user: int = Depends(get_current_user),
    org: Organizations = Depends(get_org_for_user),
):
    if not current_user:
        raise HTTPException(status_code=401, detail="Not authenticated")

    event_ids: list[str] | None = None
    if connection_id is not None:
        event_ids = await get_event_ids_by_connection(org_id=org.id, project_id=project_id, connection_id=connection_id)

    counts = await get_event_status_counts(org_id=org.id, project_id=project_id, event_ids=event_ids)
    return {
        "delivered":     counts.get("delivered", 0),
        "failed":        counts.get("failed", 0),
        "queued":        counts.get("queued", 0),
        "filtered":      counts.get("filtered", 0),
        "no_connections": counts.get("no_connections", 0),
    }


@router.get("/{source_id}/requests/data")
async def get_source_requests_data(project_id: int,source_id: int,page: int = Query(1, ge=1),per_page: int = Query(20, le=500),status:str | None = None,current_user: int = Depends(get_current_user),org: Organizations = Depends(get_org_for_user)):
    if not current_user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    items, total = await get_webhook_events_by_source(
        org_id=org.id,
        project_id=project_id,
        source_id=source_id,
        page=page,
        per_page=per_page,
        status=status
    )
    return {"items": items, "total": total, "page": page, "per_page": per_page}


@router.get("/{source_id}", response_model=ResponseOfSource)
async def get_source_route(project_id: int,source_id: int,db: AsyncSession = Depends(get_tenant_db_for_project),current_user: int = Depends(get_current_user)):
    return await get_single_source(db=db, project_id=project_id, source_id=source_id, user_id=current_user)


@router.patch("/{source_id}", response_model=ResponseOfSource)
async def update_source_route(project_id: int,source_id: int,payload: UpdateSource,db: AsyncSession = Depends(get_tenant_db_for_project),current_user: int = Depends(get_current_user)):
    return await update_source(db=db, project_id=project_id, source_id=source_id,user_id=current_user, payload=payload)


@router.delete("/{source_id}")
async def delete_source_route(project_id: int,source_id: int,db: AsyncSession = Depends(get_tenant_db_for_project),current_user: int = Depends(get_current_user)):
    return await source_delete(db=db, project_id=project_id, source_id=source_id, user_id=current_user)


@router.post("/{source_id}/toggle", response_model=SourceToggleResponse)
async def toggle_source_route(project_id: int,source_id: int,db: AsyncSession = Depends(get_tenant_db_for_project),current_user: int = Depends(get_current_user)):
    return await source_toggle(db=db, project_id=project_id, source_id=source_id, user_id=current_user)

@router.post("/{source_id}/events/{event_id}/retry")
async def retry_event_route(
    project_id: int,
    source_id: int,
    event_id: str,
    org: Organizations = Depends(get_org_for_user),
    current_user: int = Depends(get_current_user),
):
    return await retry_event(org_id=org.id, project_id=project_id, source_id=source_id, event_id=event_id)



@router.post("/{source_id}/events/bulk-retry")
async def bulk_retry_route(
    project_id: int,
    source_id: int,
    payload: BulkRetryPayload,
    org: Organizations = Depends(get_org_for_user),
    current_user: int = Depends(get_current_user),
):
    return await bulk_retry_events(org_id=org.id, project_id=project_id, source_id=source_id, event_ids=payload.event_ids)