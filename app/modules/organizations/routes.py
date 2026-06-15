from fastapi import APIRouter, Depends, Request,HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.db.parent_db import get_db
from app.modules.organizations import service
from app.modules.organizations.schemas import (
    CreateOrganization, JoinOrganization, ApproveRequest,
    RejectRequest, OrganizationResponse, JoinRequestResponse,
    MessageResponse, DeleteOrganization, DomainRuleResponse, 
    AddSubdomainRequest, RemoveSubdomainRequest)
from fastapi.responses import HTMLResponse, RedirectResponse
from app.modules.organizations import repository
from app.dependencies import get_current_user
from app.core.templates import templates



# ── Single Router ──────────────────────────────────────────────────────────
org_route = APIRouter()

# ─── Page Routes ──────────────────────────────────────────────────────────

@org_route.get("/", include_in_schema=False)
async def root():
    return RedirectResponse(url="/auth/login")

# @org_route.get("/organization/setup", response_class=HTMLResponse)
# async def setup_page(request: Request):
#     return templates.TemplateResponse(request=request, name="organization_setup.html")

@org_route.get("/organization/create", response_class=HTMLResponse)
async def create_org_page(request: Request,user_id: int = Depends(get_current_user)):
    if not user_id:
        return RedirectResponse(url="/auth/login", status_code=303)
    return templates.TemplateResponse(request=request, name="create_organization.html")

@org_route.get("/organization/join", response_class=HTMLResponse)
async def join_org_page(request: Request,user_id: int = Depends(get_current_user)):
    if not user_id:
        return RedirectResponse(url="/auth/login", status_code=303)
    return templates.TemplateResponse(request=request, name="join_organization.html")

@org_route.get("/dashboard/organization", include_in_schema=False)
async def org_dashboard_page(request: Request, db:AsyncSession=Depends(get_db),user_id: int = Depends(get_current_user)):
    if not user_id:
        return RedirectResponse(url="/auth/login", status_code=303)
    member = await repository.check_existing_member(db, user_id=user_id)
    if not member:
         return RedirectResponse(url="/api/dashboard", status_code=303)  
    return RedirectResponse(url=f"/api/organization/{member.organization_id}/dashboard", status_code=303)

@org_route.get("/dashboard/member", include_in_schema=False)
async def member_dashboard_page(request: Request, db:AsyncSession=Depends(get_db),user_id: int = Depends(get_current_user)):
    if not user_id:
        return RedirectResponse(url="/auth/login", status_code=303)
    member = await repository.check_existing_member(db, user_id=user_id)
    if not member:
        pending = await repository.get_pending_request_by_user(db, user_id)
        if pending:
            return RedirectResponse(url=f"/api/organization/{pending.organization_id}/dashboard", status_code=303)
        return RedirectResponse(url="/api/dashboard", status_code=303)
    return RedirectResponse(url=f"/api/organization/{member.organization_id}/dashboard", status_code=303)

@org_route.get("/settings/{organization_id}", response_class=HTMLResponse)
async def settings_page(request: Request, organization_id: int, db: AsyncSession = Depends(get_db), user_id: int = Depends(get_current_user)):
    if not user_id:
        return RedirectResponse(url="/auth/login", status_code=303)
    member = await repository.check_existing_member(db, user_id=user_id)
    if not member or member.organization_id != organization_id:
        return RedirectResponse(url="/auth/login", status_code=303)
    org = await repository.get_org_by_id(db, organization_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    return templates.TemplateResponse(request=request, name="settings.html", context={
        "organization_id": organization_id,
        "org_name": org.organization_name,
        "org_code": org.organization_code,
        "org_created_at": org.created_at,
        "role": member.role,
    })


@org_route.get("/dashboard", response_class=HTMLResponse)
async def dashboard_page(request: Request, db: AsyncSession = Depends(get_db), user_id: int = Depends(get_current_user)):
    if not user_id:
        return RedirectResponse(url="/auth/login", status_code=303)

    member = await repository.check_existing_member(db, user_id=user_id)
    if member:
        return RedirectResponse(url=f"/api/organization/{member.organization_id}/dashboard", status_code=303)

    pending = await repository.get_pending_request_by_user(db, user_id)
    if pending:
        return RedirectResponse(url=f"/api/organization/{pending.organization_id}/dashboard", status_code=303)

    row = await repository.get_removed_or_deleted_request(db, user_id)
    removed_from_org = row[1] if row else None
    is_org_deleted = row[0].status == "ORG_DELETED" if row else False

    return templates.TemplateResponse(request=request, name="no_org_dashboard.html", context={
        "role": "ORG_DELETED" if is_org_deleted else "NO_ORG",
        "removed": removed_from_org is not None,
        "removed_from_org": removed_from_org,
        "org_deleted": is_org_deleted
    })

# ─── Organization API ──────────────────────────────────────────────────────

@org_route.post("/organization/create", response_model=OrganizationResponse)
async def create_organization(data: CreateOrganization, db: AsyncSession = Depends(get_db),user_id: int = Depends(get_current_user)):
    if not user_id:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return await service.create_organization(db, data, user_id)

@org_route.post("/organization/join", response_model=JoinRequestResponse)
async def join_organization(data: JoinOrganization, db: AsyncSession = Depends(get_db),user_id: int = Depends(get_current_user)):
    if not user_id:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return await service.join_organization(db, data, user_id)

@org_route.post("/organization/delete", response_model=MessageResponse)
async def deactivate_org(data: DeleteOrganization, db: AsyncSession = Depends(get_db),user_id: int = Depends(get_current_user)):
    if not user_id:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return await service.deactivate_org(db, data.org_id, user_id)

# ─── Join Request Management ───────────────────────────────────────────────

@org_route.post("/organization/approve", response_model=MessageResponse)
async def approve_request(data: ApproveRequest, db: AsyncSession = Depends(get_db),user_id: int = Depends(get_current_user)):
    if not user_id:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return await service.approve_request(db, data, user_id)

@org_route.post("/organization/reject", response_model=MessageResponse)
async def reject_request(data: RejectRequest, db: AsyncSession = Depends(get_db),user_id: int = Depends(get_current_user)):
    if not user_id:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return await service.reject_request(db, data, user_id)

@org_route.get("/organization/join-requests", response_model=list[JoinRequestResponse])
async def get_join_requests(db: AsyncSession = Depends(get_db),user_id: int = Depends(get_current_user)):
    if not user_id:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return await service.get_join_requests(db, user_id)

@org_route.get("/organization/{organization_id}/members/all")
async def get_all_members(organization_id: int, db: AsyncSession = Depends(get_db), user_id: int = Depends(get_current_user)):
    if not user_id:
        raise HTTPException(status_code=401, detail="Not authenticated")
    members = await repository.get_all_org_members(db, organization_id)
    return [{"user_id": m["user_id"], "name": m["name"], "email": m["email"], "role": m["role"]} for m in members]

@org_route.delete("/organization/{organization_id}/members/{user_id}", response_model=MessageResponse)
async def remove_member(organization_id: int, user_id: int, db: AsyncSession = Depends(get_db), current_user: int = Depends(get_current_user)):
    if not current_user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return await service.remove_member(db, organization_id, user_id, current_user)



@org_route.get("/organization/{organization_id}/join-requests/count")
async def get_pending_join_request_count(
    organization_id: int,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_current_user),
):
    if not user_id:
        raise HTTPException(status_code=401, detail="Not authenticated")
    member = await repository.check_existing_member(db, user_id=user_id)
    if not member or member.organization_id != organization_id or member.role != "OWNER":
        return {"count": 0}

    count = await repository.count_pending_join_requests(db, organization_id)
    return {"count": count}


@org_route.get("/organization/deleted-org", response_class=HTMLResponse)
async def deleted_org_page(request: Request, db: AsyncSession = Depends(get_db), user_id: int = Depends(get_current_user)):
    if not user_id:
        return RedirectResponse(url="/auth/login", status_code=303)
    org = await repository.get_inactive_org_by_owner(db, user_id)
    if not org:
        return RedirectResponse(url="/", status_code=303)
    return templates.TemplateResponse(request=request, name="deleted_org_gate.html", context={
        "org_name": org.organization_name,
    })

@org_route.post("/organization/purge-deleted", response_model=MessageResponse)
async def purge_deleted_org(db: AsyncSession = Depends(get_db), user_id: int = Depends(get_current_user)):
    if not user_id:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return await service.purge_deleted_org(db, user_id)

@org_route.post("/organization/reactivate", response_model=MessageResponse)
async def reactivate_org(db: AsyncSession = Depends(get_db), user_id: int = Depends(get_current_user)):
    if not user_id:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return await service.reactivate_deleted_org(db, user_id)


# ─── DOMAIN CONTROL ───────────────────────────────────────────────────────────

@org_route.get("/organization/{organization_id}/domain", response_model=DomainRuleResponse)
async def get_domain_rule(organization_id: int, db: AsyncSession = Depends(get_db), user_id: int = Depends(get_current_user),):
    if not user_id:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return await service.get_domain_rule(db, organization_id, user_id)


@org_route.post("/organization/{organization_id}/domain/subdomains", response_model=DomainRuleResponse)
async def add_subdomain(organization_id: int, data: AddSubdomainRequest, db: AsyncSession = Depends(get_db), user_id: int = Depends(get_current_user),):
    if not user_id:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return await service.add_subdomain(db, organization_id, data.subdomain, user_id)


@org_route.delete("/organization/{organization_id}/domain/subdomains", response_model=DomainRuleResponse)
async def remove_subdomain(organization_id: int, data: RemoveSubdomainRequest, db: AsyncSession = Depends(get_db), user_id: int = Depends(get_current_user),):
    if not user_id:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return await service.remove_subdomain(db, organization_id, data.subdomain, user_id)