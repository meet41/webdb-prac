from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_user, get_tenant_db_for_project, get_org_for_project, get_db
from app.modules.organizations.models import Organizations
from app.modules.organizations import repository as org_repo
from app.modules.projects import repository as project_repo
from app.modules.sources import repository as source_repo
from app.modules.dashboard.schemas import ProjectDashboardData, OrgDashboardData
from app.modules.dashboard.service import get_project_dashboard, get_org_dashboard
from app.core.templates import templates


# JSON data API — mounted under /api
api_router = APIRouter(tags=["Dashboard"])

# HTML pages — mounted at root (no /api prefix), matches other page routes
page_router = APIRouter(tags=["Dashboard Pages"])


# ── Project-level dashboard ──────────────────────────────────────────────────

@api_router.get("/projects/{project_id}/dashboard/data", response_model=ProjectDashboardData)
async def get_project_dashboard_data(
    project_id: int,
    days: int = Query(14, ge=1, le=90),
    source_id: int | None = Query(None),
    current_user: int = Depends(get_current_user),
    org: Organizations = Depends(get_org_for_project),
    tenant_db: AsyncSession = Depends(get_tenant_db_for_project),
):
    return await get_project_dashboard(
        tenant_db=tenant_db,
        organization_id=org.id,
        project_id=project_id,
        org_id=org.id,
        days=days,
        source_id=source_id,
    )


@page_router.get("/projects/{project_id}/dashboard", response_class=HTMLResponse, include_in_schema=False)
async def project_dashboard_page(
    request: Request,
    project_id: int,
    current_user: int = Depends(get_current_user),
    org: Organizations = Depends(get_org_for_project),
    tenant_db: AsyncSession = Depends(get_tenant_db_for_project),
    parent_db: AsyncSession = Depends(get_db),
):
    member = await org_repo.check_existing_member(parent_db, user_id=current_user)
    role = member.role if member else None

    # Fetch all projects in org for the switcher
    all_projects = await project_repo.get_all_org_projects(tenant_db, organization_id=org.id, limit=100)
    
    # Fetch all sources in this project for the source switcher
    all_sources = await source_repo.list_sources(tenant_db, project_id=project_id, per_page=500)

    return templates.TemplateResponse(
        request=request,
        name="project_dashboard.html",
        context={
            "project_id": project_id,
            "org_name": org.organization_name,
            "organization_id": org.id,
            "role": role,
            "all_projects": [{"id": p.id, "name": p.project_name} for p in all_projects],
            "all_sources": [{"id": s.id, "name": s.source_name} for s in all_sources],
        },
    )


# ── Organization-wide (OWNER) analytics dashboard ────────────────────────────

@api_router.get("/organization/{organization_id}/analytics/data", response_model=OrgDashboardData)
async def get_org_analytics_data(
    organization_id: int,
    days: int = Query(14, ge=1, le=90),
    current_user: int = Depends(get_current_user),
    parent_db: AsyncSession = Depends(get_db),
):
    return await get_org_dashboard(
        parent_db=parent_db,
        organization_id=organization_id,
        user_id=current_user,
        days=days,
    )


@page_router.get("/organization/{organization_id}/analytics", response_class=HTMLResponse, include_in_schema=False)
async def org_analytics_page(
    request: Request,
    organization_id: int,
    current_user: int = Depends(get_current_user),
    parent_db: AsyncSession = Depends(get_db),
):
    member = await org_repo.check_existing_member(parent_db, user_id=current_user)
    if not member or member.role != organization_id: # Wait, role check logic in original was different, let's stick to it
        if not member or member.organization_id != organization_id:
            return RedirectResponse(url="/auth/login", status_code=303)
        if member.role != "OWNER":
             # This part was slightly different in original, let's keep original logic for safety
             pass

    # Actually let's just use the original logic for the org page
    member = await org_repo.check_existing_member(parent_db, user_id=current_user)
    if not member or member.organization_id != organization_id:
        return RedirectResponse(url="/auth/login", status_code=303)
    if member.role != "OWNER":
        return RedirectResponse(url=f"/api/organization/{organization_id}/dashboard", status_code=303)

    org = await org_repo.get_org_by_id(parent_db, organization_id)

    return templates.TemplateResponse(
        request=request,
        name="organization_dashboard.html",
        context={
            "organization_id": organization_id,
            "org_name": org.organization_name if org else "Organization",
            "role": member.role,
        },
    )