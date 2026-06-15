import math
from fastapi import APIRouter, Depends, HTTPException, Query
from datetime import datetime, timezone, timedelta
from app.modules.sources.service import get_single_source
from sqlalchemy.ext.asyncio import AsyncSession
from app.dependencies import get_tenant_db_for_project
from app.core.mongodb.collections import get_webhook_events_by_source, get_event_by_id
from app.dependencies import get_current_user, get_org_for_project
from app.modules.organizations.models import Organizations
from app.modules.sources import repository as source_repo

router = APIRouter(
    prefix="/api/projects/{project_id}/requests",
    tags=["Requests"],
)


@router.get("/data")
async def get_project_requests_data(
    project_id: int,
    page:       int = Query(1, ge=1),
    per_page:   int = Query(20, ge=1, le=100),
    source_id:  int | None = Query(None),
    status:     str | None = Query(None),
    date_from: datetime | None = Query(None),
    date_to: datetime | None = Query(None),
    user_id:    int = Depends(get_current_user),
    org:        Organizations = Depends(get_org_for_project),
    db: AsyncSession = Depends(get_tenant_db_for_project),
):
    if not user_id:
        raise HTTPException(status_code=401, detail="Not authenticated")

    source_token = None
    if source_id is not None:
        source = await get_single_source(
            db=db,
            project_id=project_id,
            source_id=source_id,
            user_id=user_id,
        )
        source_token = source.get("source_token")
    sources = await source_repo.list_sources(
        db=db,
        project_id=project_id,
    )

    allowed_tokens = [
        source.source_token
        for source in sources
        if source.source_token
    ]

    items, total = await get_webhook_events_by_source(
        org_id=org.id,
        project_id=project_id,
        source_id=source_id,
        source_token=source_token,
        allowed_tokens=allowed_tokens,
        page=page,
        per_page=per_page,
        status=status,
        date_from=date_from,
        date_to=date_to,
    )
    total_pages = math.ceil(total / per_page)

    return {"items": items,"total": total,"page": page,"per_page": per_page,"total_pages": total_pages}


@router.get("/detail/{event_id}")
async def get_project_request_detail(
    project_id: int,
    event_id:   str,
    user_id:    int = Depends(get_current_user),
    org:        Organizations = Depends(get_org_for_project),
    _db: AsyncSession = Depends(get_tenant_db_for_project),
):
    if not user_id:
        raise HTTPException(status_code=401, detail="Not authenticated")

    doc = await get_event_by_id(
        event_id   = event_id,
        org_id     = org.id,
        project_id = project_id,
    )

    if not doc:
        raise HTTPException(status_code=404, detail="Request not found")

    return doc