from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from app.dependencies import get_current_user, get_tenant_db_for_project
from app.modules.issues import service
from app.modules.issues.schemas import CreateTrigger, UpdateTrigger

router = APIRouter(prefix="/projects/{project_id}/issues", tags=["Issues"])
trigger_router = APIRouter(prefix="/projects/{project_id}/issue-triggers", tags=["Issue Triggers"])


# ─── Issues ───────────────────────────────────────────────────────────────────

@router.get("")
async def list_issues(
    project_id: int,
    status: str | None = Query(None),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, le=100),
    db: AsyncSession = Depends(get_tenant_db_for_project),
    current_user: int = Depends(get_current_user),
):
    return await service.list_issues(db, project_id, status, page, per_page)


@router.get("/{issue_id}")
async def get_issue(
    project_id: int,
    issue_id: int,
    db: AsyncSession = Depends(get_tenant_db_for_project),
    current_user: int = Depends(get_current_user),
):
    return await service.get_issue(db, project_id, issue_id)


@router.post("/{issue_id}/acknowledge")
async def acknowledge(
    project_id: int,
    issue_id: int,
    db: AsyncSession = Depends(get_tenant_db_for_project),
    current_user: int = Depends(get_current_user),
):
    return await service.acknowledge_issue(db, project_id, issue_id)


@router.post("/{issue_id}/resolve")
async def resolve(
    project_id: int,
    issue_id: int,
    db: AsyncSession = Depends(get_tenant_db_for_project),
    current_user: int = Depends(get_current_user),
):
    return await service.resolve_issue(db, project_id, issue_id)


@router.post("/{issue_id}/close")
async def close(
    project_id: int,
    issue_id: int,
    db: AsyncSession = Depends(get_tenant_db_for_project),
    current_user: int = Depends(get_current_user),
):
    return await service.close_issue(db, project_id, issue_id)


@router.post("/{issue_id}/reopen")
async def reopen(
    project_id: int,
    issue_id: int,
    db: AsyncSession = Depends(get_tenant_db_for_project),
    current_user: int = Depends(get_current_user),
):
    return await service.reopen_issue(db, project_id, issue_id)


# ─── Triggers ─────────────────────────────────────────────────────────────────

@trigger_router.get("")
async def list_triggers(
    project_id: int,
    db: AsyncSession = Depends(get_tenant_db_for_project),
    current_user: int = Depends(get_current_user),
):
    return await service.list_triggers(db, project_id)


@trigger_router.post("", status_code=201)
async def create_trigger(
    project_id: int,
    payload: CreateTrigger,
    db: AsyncSession = Depends(get_tenant_db_for_project),
    current_user: int = Depends(get_current_user),
):
    return await service.create_trigger(db, project_id, current_user, payload)


@trigger_router.patch("/{trigger_id}")
async def update_trigger(
    project_id: int,
    trigger_id: int,
    payload: UpdateTrigger,
    db: AsyncSession = Depends(get_tenant_db_for_project),
    current_user: int = Depends(get_current_user),
):
    return await service.update_trigger(db, project_id, trigger_id, payload)


@trigger_router.delete("/{trigger_id}")
async def delete_trigger(
    project_id: int,
    trigger_id: int,
    db: AsyncSession = Depends(get_tenant_db_for_project),
    current_user: int = Depends(get_current_user),
):
    return await service.delete_trigger(db, project_id, trigger_id)


@trigger_router.post("/{trigger_id}/toggle")
async def toggle_trigger(
    project_id: int,
    trigger_id: int,
    db: AsyncSession = Depends(get_tenant_db_for_project),
    current_user: int = Depends(get_current_user),
):
    return await service.toggle_trigger(db, project_id, trigger_id)


@trigger_router.post("/{trigger_id}/toggle-email")
async def toggle_trigger_email(
    project_id: int,
    trigger_id: int,
    db: AsyncSession = Depends(get_tenant_db_for_project),
    current_user: int = Depends(get_current_user),
):
    return await service.toggle_trigger_email(db, project_id, trigger_id)