import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, Depends, HTTPException
from fastapi.responses import RedirectResponse, HTMLResponse
from starlette.middleware.sessions import SessionMiddleware
from app.modules.sources.routes import router as sources_router
from app.modules.destinations.routes import router as destinations_router
from app.modules.connections.routes import router as connections_router
from app.modules.organizations.routes import org_route
from app.modules.projects.routes import proj_routes
from app.modules.auth.routes import auth_router
from app.modules.organizations.models import Organizations
from app.dependencies import get_org_for_user, get_current_user
from app.core.db.base import Base
from app.core.db.parent_db import engine, create_parent_db_if_not_exists
from app.core.db.tenant_db import close_all_tenant_engines
from app.core.templates import templates
from app.modules.requests.routes import router as request_router
from app.config import settings
from fastapi.staticfiles import StaticFiles 
from app.modules.issues.routes import router as issues_router, trigger_router as issues_trigger_router
from app.modules.dashboard.routes import api_router as project_dashboard_api_router, page_router as project_dashboard_page_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    await create_parent_db_if_not_exists()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    await close_all_tenant_engines()

app = FastAPI(title="Webhook Platform UI", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="app/static"), name="static")
app.add_middleware(SessionMiddleware, secret_key=settings.JWT_SECRET_KEY)
app.include_router(request_router)

@app.exception_handler(401)
async def unauthorized_handler(request, exc):
    return RedirectResponse(url="/auth/login",status_code=303)

@app.middleware("http")
async def token_refresh_middleware(request: Request,call_next):
    try:
        response = await call_next(request)

    except HTTPException as exc:

        if exc.status_code == 401:
            response = RedirectResponse(url="/auth/login",status_code=303)
            response.delete_cookie("access_token",path="/")
            return response
        raise

    new_access = getattr(request.state,"new_access_token",None)

    if new_access:
        response.set_cookie(key="access_token",value=new_access,httponly=True,path="/",samesite="lax",max_age=settings.REFRESH_TOKEN_DAYS * 24 * 60 * 60)

    if getattr(request.state,"token_expired",False):
        response = RedirectResponse(url="/auth/login?msg=Session expired",status_code=303)
        response.delete_cookie("access_token",path="/")
        return response

    return response

app.include_router(proj_routes, prefix="/api", tags=["Project"])
app.include_router(sources_router, prefix="/api")
app.include_router(destinations_router, prefix="/api")
app.include_router(connections_router, prefix="/api")
app.include_router(org_route, prefix="/api")
app.include_router(auth_router)
app.include_router(issues_router, prefix="/api")
app.include_router(issues_trigger_router, prefix="/api")
app.include_router(project_dashboard_api_router, prefix="/api")
app.include_router(project_dashboard_page_router)

def _org_ctx(org: Organizations) -> dict:
    return {"org_name": org.organization_name, "organization_id": org.id}


@app.get("/projects/{project_id}/requests", response_class=HTMLResponse)
async def requests_page(
    request: Request,
    project_id: str,
    current_user: int = Depends(get_current_user),
    org: Organizations = Depends(get_org_for_user)
):
    """Project-level requests page (all sources in project)"""
    if not current_user:
        return RedirectResponse(url="/auth/login", status_code=303)
    
    response = templates.TemplateResponse(
        request=request,
        name="source_requests.html",
        context={"project_id": project_id, **_org_ctx(org)}
    )
    
    new_access = getattr(request.state, "new_access_token", None)
    if new_access:
        response.set_cookie(
            key="access_token",
            value=new_access,
            httponly=True,
            path="/",
            samesite="lax",
            max_age=15 * 60
        )
    
    return response


@app.get("/projects/{project_id}/sources", response_class=HTMLResponse)
async def sources_page(
    request: Request,
    project_id: str,
    org: Organizations = Depends(get_org_for_user)
):
    return templates.TemplateResponse(
        request=request,
        name="source.html",
        context={"project_id": project_id, **_org_ctx(org)}
    )


@app.get("/projects/{project_id}/sources/{source_id}", response_class=HTMLResponse)
async def source_overview_page(
    request: Request,
    project_id: str,
    source_id: str,
    org: Organizations = Depends(get_org_for_user)
):
    return templates.TemplateResponse(
        request=request,
        name="source_overview.html",
        context={"project_id": project_id, "source_id": source_id, **_org_ctx(org)}
    )


@app.get("/projects/{project_id}/sources/{source_id}/settings", response_class=HTMLResponse)
async def source_settings_page(
    request: Request,
    project_id: str,
    source_id: str,
    org: Organizations = Depends(get_org_for_user)
):
    return templates.TemplateResponse(
        request=request,
        name="source_setting.html",
        context={"project_id": project_id, "source_id": source_id, **_org_ctx(org)}
    )


@app.get("/projects/{project_id}/sources/{source_id}/requests", response_class=HTMLResponse)
async def source_requests_page(
    request: Request,
    project_id: str,
    source_id: str,
    org: Organizations = Depends(get_org_for_user)
):
    """Source-specific requests page (deprecated - use /projects/{id}/requests instead)"""
    return templates.TemplateResponse(
        request=request,
        name="source_requests.html",
        context={"project_id": project_id, "source_id": source_id, **_org_ctx(org)}
    )


@app.get("/projects/{project_id}/destinations", response_class=HTMLResponse)
async def destinations_page(
    request: Request,
    project_id: str,
    org: Organizations = Depends(get_org_for_user)
):
    return templates.TemplateResponse(
        request=request,
        name="destinations.html",
        context={"project_id": project_id, **_org_ctx(org)}
    )


@app.get("/projects/{project_id}/destinations/{destination_id}", response_class=HTMLResponse)
async def destination_overview_page(
    request: Request,
    project_id: str,
    destination_id: str,
    org: Organizations = Depends(get_org_for_user)
):
    return templates.TemplateResponse(
        request=request,
        name="destination_overview.html",
        context={"project_id": project_id, "destination_id": destination_id, **_org_ctx(org)}
    )


@app.get("/projects/{project_id}/destinations/{destination_id}/settings", response_class=HTMLResponse)
async def destination_settings_page(
    request: Request,
    project_id: str,
    destination_id: str,
    org: Organizations = Depends(get_org_for_user)
):
    return templates.TemplateResponse(
        request=request,
        name="destination_setting.html",
        context={"project_id": project_id, "destination_id": destination_id, **_org_ctx(org)}
    )


@app.get("/projects/{project_id}/connections", response_class=HTMLResponse)
async def connections_page(
    request: Request,
    project_id: str,
    org: Organizations = Depends(get_org_for_user)
):
    return templates.TemplateResponse(
        request=request,
        name="connections.html",
        context={"project_id": project_id, **_org_ctx(org)}
    )


@app.get("/projects/{project_id}/connections/{connection_id}")
async def connection_overview_page(request: Request, project_id: str, connection_id: str, org: Organizations = Depends(get_org_for_user)):
    return templates.TemplateResponse(request=request, name="connection_overview.html", context={"project_id": project_id, "connection_id": connection_id, **_org_ctx(org)})

@app.get("/projects/{project_id}/issues")
async def issues_page(request: Request, project_id: str, org: Organizations = Depends(get_org_for_user)):
    return templates.TemplateResponse(request=request, name="issues.html", context={"project_id": project_id, **_org_ctx(org)})

@app.get("/projects/{project_id}/issues/triggers")
async def issue_triggers_page(request: Request, project_id: str, org: Organizations = Depends(get_org_for_user)):
    return templates.TemplateResponse(request=request, name="issue_triggers.html", context={"project_id": project_id, **_org_ctx(org)})

@app.get("/projects/{project_id}/issues/{issue_id}")
async def issue_detail_page(request: Request, project_id: str, issue_id: str, org: Organizations = Depends(get_org_for_user)):
    return templates.TemplateResponse(request=request, name="issue_detail.html", context={"project_id": project_id, "issue_id": issue_id, **_org_ctx(org)})

@app.get("/projects/{project_id}/events")
async def events_page(request: Request, project_id: str, org: Organizations = Depends(get_org_for_user)):
    return templates.TemplateResponse(request=request, name="events.html", context={"project_id": project_id, **_org_ctx(org)})