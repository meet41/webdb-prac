from fastapi import APIRouter, Query, Depends, HTTPException
from app.dependencies import get_current_user, get_org_for_project
from app.core.mongodb.collections import get_webhook_events_by_source, get_event_by_id
from app.modules.organizations.models import Organizations
from app.dependencies import get_tenant_db
from sqlalchemy.ext.asyncio import AsyncSession
from app.modules.sources.service import get_single_source

requests_router = APIRouter(prefix="/projects/{project_id}/requests", tags=["Requests"])


@requests_router.get("/data")
async def get_project_requests_data(
    project_id: int,
    page: int = Query(1, ge=1),
    per_page: int = Query(20, le=100),
    source_id: str | None = Query(None),
    db: AsyncSession = Depends(get_tenant_db),
    current_user: int = Depends(get_current_user),
    org: Organizations = Depends(get_org_for_project)
):
    """Get all requests for a project (all sources), optionally filtered by source_id"""
    if not current_user:
        raise HTTPException(status_code=401, detail="Not authenticated")

    source_token = None
    if source_id:
        source = await get_single_source(
            db=db,
            project_id=project_id,
            source_id=int(source_id),
            user_id=current_user,
        )
        source_token = source.get("source_token")
        items, total = await get_webhook_events_by_source(
            org_id=org.id,
            project_id=project_id,
            source_id=None,
            source_token=source_token,
            page=page,
            per_page=per_page,
            status=None,
        )
    else:
        # Get all requests for the project (from all sources)
        items, total = await get_webhook_events_by_source(
            org_id=org.id,
            project_id=project_id,
            source_id=None,
            source_token=None,
            page=page,
            per_page=per_page,
            status=None,
        )

    return {"items": items, "total": total, "page": page, "per_page": per_page}


@requests_router.get("/detail/{event_id}")
async def get_project_request_detail(
    project_id: int,
    event_id: str,
    current_user: int = Depends(get_current_user),
    org: Organizations = Depends(get_org_for_project)
):
    """Get details of a specific request (project-level, any source)"""
    if not current_user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    doc = await get_event_by_id(
        event_id=event_id,
        org_id=org.id,
        project_id=project_id
    )
    
    if not doc:
        raise HTTPException(status_code=404, detail="Event not found")
    
    return doc