from fastapi import APIRouter, Depends, Request, Form,HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse,JSONResponse
from app.core.db.parent_db import get_db
from sqlalchemy.ext.asyncio import AsyncSession
from app.dependencies import get_current_user
from app.modules.projects.schemas import CreateProject, UpdateProject, GiveProjectAccess, RevokeProjectAccess
from app.modules.projects.service import show_all_projects, create_project, delete_project, change_proj_name, provide_project_access, revoke_project_access, fetch_project_members
from app.modules.projects.repository import count_total_projects
from app.core.templates import templates

proj_routes = APIRouter()




@proj_routes.get("/organization/{organization_id:int}/dashboard", response_class=HTMLResponse)
async def show_dashboard(request: Request, organization_id: int, msg: str = None, err: str = None, db: AsyncSession = Depends(get_db), user_id: int = Depends(get_current_user)):
    if not user_id:
        return RedirectResponse(url="/auth/login", status_code=303)

    try:
        # We call show_all_projects to get role and org_detail
        _, role, user, org_detail = await show_all_projects(user_id=user_id, organization_id=organization_id, parent_db=db, limit=1)
    except HTTPException as e:
        if e.status_code == 403:
            return RedirectResponse(url="/api/dashboard", status_code=303)
        if e.status_code == 404:
            return RedirectResponse(url="/", status_code=303)
        raise   

    # Pick template based on role
    template = "organization_dashboard.html" if role == "OWNER" else "member_dashboard.html"

    return templates.TemplateResponse(request=request, name=template, context={
        "role":role,
        "msg": msg,
        "err": err,
        "username": user.name,
        "user_since" : user.created_at,
        "org_code" : org_detail.organization_code,
        "org_created_at" : org_detail.created_at,
        "org_name" : org_detail.organization_name,
        "organization_id": organization_id,
        "total_projects": await count_total_projects(organization_id, db),
    })


@proj_routes.get("/organization/{organization_id:int}/projects-directory", response_class=HTMLResponse)
async def show_projects_directory(request: Request, organization_id: int, page: int = 1, msg: str = None, err: str = None, db: AsyncSession = Depends(get_db), user_id: int = Depends(get_current_user)):
    if not user_id:
        return RedirectResponse(url="/auth/login", status_code=303)
    limit = 20
    offset = (page - 1) * limit

    try:
        projects, role, user, org_detail = await show_all_projects(user_id=user_id, organization_id=organization_id, parent_db=db, limit=limit, offset=offset)
    except HTTPException as e:
        if e.status_code in (403, 404):
            return RedirectResponse(url="/", status_code=303)
        raise

    return templates.TemplateResponse(request=request, name="projects_directory.html", context={
        "projects": projects,
        "role":role,
        "msg": msg,
        "err": err,
        "page": page,
        "has_next": len(projects) == limit,
        "org_name" : org_detail.organization_name,
        "organization_id": organization_id,
    })

@proj_routes.get("/organization/{organization_id:int}/new_project", response_class=HTMLResponse)
async def get_new_project_form(request:Request, organization_id:int,user_id: int = Depends(get_current_user)):
    if not user_id:
        return RedirectResponse(url="/auth/login", status_code=303)
    return templates.TemplateResponse(request=request, name='create_project.html', context={"organization_id":organization_id})

@proj_routes.post("/organization/{organization_id:int}/new_project", response_class=HTMLResponse)
async def new_project(request:Request, organization_id:int, project_name:str=Form(), db:AsyncSession=Depends(get_db), user_id: int = Depends(get_current_user)):
    if not user_id:
        raise HTTPException(status_code=401, detail="Not authenticated")
    proj_data = CreateProject(project_name=project_name)
    new_project = await create_project(user_id=user_id, organization_id=organization_id, proj_data=proj_data, parent_db=db)
    return RedirectResponse(url=f'/api/organization/{organization_id}/projects-directory?msg=Project+created+successfully', status_code=303)


@proj_routes.get("/organization/{organization_id:int}/delete_project", response_class=HTMLResponse)
async def remove_project_form(request: Request, organization_id: int, project_id: int,user_id: int = Depends(get_current_user)):
    if not user_id:
        return RedirectResponse(url="/auth/login", status_code=303)
    return templates.TemplateResponse(request=request, name='delete_project.html', context={"organization_id": organization_id, "project_id": project_id})

@proj_routes.post("/organization/{organization_id:int}/delete_project", response_class=HTMLResponse)
async def remove_project(organization_id: int, project_id: int = Form(), db: AsyncSession = Depends(get_db), user_id: int = Depends(get_current_user)): 
    if not user_id:
        raise HTTPException(status_code=401, detail="Not authenticated")
    result = await delete_project(user_id=user_id, organization_id=organization_id, project_id=project_id, parent_db=db)
    return RedirectResponse(url=f'/api/organization/{organization_id}/dashboard?msg=Project+deleted+successfully', status_code=303)




@proj_routes.get("/organization/{organization_id:int}/project/update_name", response_class=HTMLResponse)
async def get_update_name_form(request: Request, organization_id: int, project_id: int,user_id: int = Depends(get_current_user)):
    if not user_id:
        return RedirectResponse(url="/auth/login", status_code=303)
    return templates.TemplateResponse(request=request, name='update_project_name.html', context={"organization_id": organization_id, "project_id": project_id})

@proj_routes.post("/organization/{organization_id:int}/project/update_name", response_class=HTMLResponse)
async def update_name(request: Request, organization_id: int, project_id: int = Form(), project_name: str = Form(), db: AsyncSession = Depends(get_db), user_id: int = Depends(get_current_user)):
    if not user_id:
        raise HTTPException(status_code=401, detail="Not authenticated")
    proj_data = UpdateProject(project_name=project_name)
    result = await change_proj_name(user_id=user_id, organization_id=organization_id, project_id=project_id, proj_data=proj_data, parent_db=db)
    return RedirectResponse(url=f'/api/organization/{organization_id}/dashboard?msg=Project+renamed+successfully', status_code=303)




@proj_routes.get("/organization/{organization_id:int}/project/{project_id:int}/give_access", response_class=HTMLResponse)
async def get_give_access_form(request: Request, organization_id: int, project_id: int,user_id: int = Depends(get_current_user)):
    if not user_id:
        return RedirectResponse(url="/auth/login", status_code=303)
    return templates.TemplateResponse(request=request, name='give_project_access.html', context={"organization_id": organization_id, "project_id": project_id})

@proj_routes.post("/organization/{organization_id:int}/project/{project_id:int}/give_access", response_class=HTMLResponse)
async def give_project_access(request: Request, organization_id: int, project_id: int, user_ids: str = Form(), db: AsyncSession = Depends(get_db), user_id: int = Depends(get_current_user)):
    if not user_id:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    parsed_ids = [int(uid.strip()) for uid in user_ids.split(",") if uid.strip().isdigit()]
    if not parsed_ids:
        return RedirectResponse(url=f'/api/organization/{organization_id}/dashboard?err=Invalid+or+missing+user+IDs', status_code=303)

    access_user = GiveProjectAccess(user_ids=parsed_ids)
    result = await provide_project_access(user_id=user_id, organization_id=organization_id, project_id=project_id, access_user=access_user, parent_db=db)
    
    accept = request.headers.get("accept", "")
    if "application/json" in accept:
        return JSONResponse(content=result) # <-- FIXED LINE
        
    return RedirectResponse(url=f'/api/organization/{organization_id}/dashboard?msg=Access+granted+successfully', status_code=303)



@proj_routes.get("/organization/{organization_id:int}/project/{project_id:int}/remove_access", response_class=HTMLResponse)
async def get_remove_access_form(request: Request, organization_id: int, project_id: int,user_id: int = Depends(get_current_user)):
    if not user_id:
        return RedirectResponse(url="/auth/login", status_code=303)
    return templates.TemplateResponse(request=request, name='remove_project_access.html', context={"organization_id": organization_id, "project_id": project_id})

@proj_routes.post("/organization/{organization_id:int}/project/{project_id:int}/remove_access", response_class=HTMLResponse)
async def remove_project_access(request: Request, organization_id: int, project_id: int, user_ids: str = Form(), db: AsyncSession = Depends(get_db), user_id: int = Depends(get_current_user)):
    
    if not user_id:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    parsed_ids = [int(uid.strip()) for uid in user_ids.split(",") if uid.strip().isdigit()]
    if not parsed_ids:
        return RedirectResponse(url=f'/api/organization/{organization_id}/dashboard?err=Invalid+or+missing+user+IDs', status_code=303)
    
    revoke_user = RevokeProjectAccess(user_ids=parsed_ids)
    result = await revoke_project_access(user_id=user_id, organization_id=organization_id, project_id=project_id, revoke_user=revoke_user, parent_db=db)
    
    accept = request.headers.get("accept", "")
    if "application/json" in accept:
        return JSONResponse(content=result) # <-- FIXED LINE
        
    return RedirectResponse(url=f'/api/organization/{organization_id}/dashboard?msg=Access+revoked+successfully', status_code=303)


@proj_routes.get("/organization/{organization_id:int}/project/{project_id:int}/members")
async def view_project_members(request:Request, organization_id: int, project_id: int, db: AsyncSession = Depends(get_db), user_id: int = Depends(get_current_user)):
    if not user_id:
        raise HTTPException(status_code=401, detail="Not authenticated")
    project_name, members = await fetch_project_members(user_id=user_id, organization_id=organization_id, project_id=project_id, parent_db=db)
    # Return JSON if requested (used by settings page)
    accept = request.headers.get("accept", "")
    fmt = request.query_params.get("format", "")
    if "application/json" in accept or fmt == "json":
        return {"project_name": project_name, "members": members}
    return templates.TemplateResponse(request=request, name='project_members.html', 
        context={
            "organization_id": organization_id,
            "project_id": project_id,
            "project_name": project_name,
            "members": members
        })
    
@proj_routes.get("/organization/{organization_id:int}/projects/list")
async def list_projects_json(organization_id: int, db: AsyncSession = Depends(get_db), user_id: int = Depends(get_current_user)):
    if not user_id:
        raise HTTPException(status_code=401, detail="Not authenticated")
    projects, role, user, org_detail = await show_all_projects(user_id=user_id, organization_id=organization_id, parent_db=db)
    return [{"id": p.id, "project_name": p.project_name} for p in projects]