from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.db.tenant_db import get_tenant_async_session
from .repository import get_organization_by_id, get_org_owner, get_user_projects, get_all_org_projects, create_new_project, add_project_admin, get_project_admin, soft_delete_project, update_project_name, check_org_active, check_project_active, add_users_to_project, get_org_members_by_user_ids, get_existing_project_members, remove_users_from_project, get_org_member, get_project_by_name, get_user_by_id, get_project_members_with_users, get_org_detail_by_id
from app.modules.organizations.repository import check_pending_request

async def show_all_projects(user_id: int, organization_id: int, parent_db: AsyncSession, limit: int = 20, offset: int = 0):

    organization = await get_organization_by_id(db=parent_db, organization_id=organization_id)
    if not organization:
        raise HTTPException(status_code=404, detail="Organization not found")

    member = await get_org_member(db=parent_db, user_id=user_id, organization_id=organization_id)
    role = member.role if member else None

    if not member:
        # Check if there is a pending join request
        pending = await check_pending_request(db=parent_db, organization_id=organization_id, user_id=user_id)
        if pending:
            role = "PENDING"
        else:
            raise HTTPException(status_code=403, detail="You are not a member of this organization")
    
    user = await get_user_by_id(user_id=user_id, parent_db=parent_db)
    org_detail = await get_org_detail_by_id(organization_id=organization_id, parent_db=parent_db)

    # If role is PENDING, we don't show any projects
    if role == "PENDING":
        return [], role, user, org_detail

    async with get_tenant_async_session(organization.database_name) as tenant_db:
        # Org owners see ALL projects; regular members only see projects they belong to
        if member.role == "OWNER":
            projects = await get_all_org_projects(tenant_db=tenant_db, organization_id=organization_id, limit=limit, offset=offset)
        else:
            projects = await get_user_projects(tenant_db=tenant_db, user_id=user_id, organization_id=organization_id, limit=limit, offset=offset)
        return projects, member.role, user, org_detail

async def create_project(user_id: int, organization_id: int, proj_data, parent_db: AsyncSession):

    organization = await get_organization_by_id(db=parent_db, organization_id=organization_id)
    if not organization:
        raise HTTPException(status_code=404, detail="Organization not found")

    admin_org = await get_org_owner(db=parent_db, user_id=user_id, organization_id=organization_id)
    if not admin_org:
        raise HTTPException(status_code=403, detail="Only Organization admin can access this")
    
    async with get_tenant_async_session(organization.database_name) as tenant_db:
        try:
            existing = await get_project_by_name(tenant_db=tenant_db, organization_id=organization_id, project_name=proj_data.project_name)
            if existing:
                raise HTTPException(status_code=400, detail="A project with this name already exists in the organization")
            
            new_project = await create_new_project(tenant_db=tenant_db, project_name=proj_data.project_name, user_id=user_id, organization_id=organization_id)
            await add_project_admin(tenant_db=tenant_db, project_id=new_project.id, user_id=user_id)
            await tenant_db.commit()
            await tenant_db.refresh(new_project)
            return new_project
        except HTTPException:
            raise
        except Exception as e:
            await tenant_db.rollback()
            raise HTTPException(status_code=500, detail=str(e))



async def delete_project(user_id: int, organization_id: int, project_id: int, parent_db: AsyncSession):

    organization = await get_organization_by_id(db=parent_db, organization_id=organization_id)
    if not organization:
        raise HTTPException(status_code=404, detail="Organization not found")

    async with get_tenant_async_session(organization.database_name) as tenant_db:
        try:
            admin_proj = await get_project_admin(tenant_db=tenant_db, user_id=user_id, project_id=project_id)
            if not admin_proj:
                raise HTTPException(status_code=403, detail='Only Project admin can access this')
            
            project = await check_project_active(tenant_db=tenant_db, organization_id=organization_id, project_id=project_id)
            if not project:
                raise HTTPException(status_code=404, detail="Project not found or already deleted")
            
            await soft_delete_project(tenant_db=tenant_db, organization_id=organization_id, project_id=project_id)
            await tenant_db.commit()
            return {
                "msg": "Project deleted successfully"
                    }
        except Exception as e:
            await tenant_db.rollback()
            raise HTTPException(status_code=500, detail=str(e))


async def change_proj_name(user_id: int, organization_id: int, project_id: int, proj_data, parent_db: AsyncSession):
    
    organization = await get_organization_by_id(db=parent_db, organization_id=organization_id)
    if not organization:
        raise HTTPException(status_code=404, detail="Organization not found")

    async with get_tenant_async_session(organization.database_name) as tenant_db:
        try:
            admin = await get_project_admin(tenant_db=tenant_db, user_id=user_id, project_id=project_id)
            if not admin:
                raise HTTPException(status_code=403, detail="Only project admin can rename this project")

            project = await check_project_active(tenant_db=tenant_db, organization_id=organization_id, project_id=project_id)
            if not project:
                raise HTTPException(status_code=400, detail="Project is inactive or does not exist")

            existing = await get_project_by_name(tenant_db=tenant_db, organization_id=organization_id, project_name=proj_data.project_name)
            if existing and existing.id != project_id:
                raise HTTPException(status_code=400, detail="A project with this name already exists in the organization")

            await update_project_name(tenant_db=tenant_db, organization_id=organization_id, project_id=project_id, project_name=proj_data.project_name)
            await tenant_db.commit()    
            return {"msg": "Project name updated successfully"}
        except HTTPException:
            raise
        except Exception as e:
            await tenant_db.rollback()
            raise HTTPException(status_code=500, detail=str(e))
    

async def provide_project_access(user_id, organization_id, project_id, access_user, parent_db):
    organization = await get_organization_by_id(db=parent_db, organization_id=organization_id)
    if not organization:
        raise HTTPException(status_code=404, detail="Organization not found")

    # Org OWNERs can always manage project access without needing project-admin role
    is_org_owner = await get_org_owner(db=parent_db, user_id=user_id, organization_id=organization_id)

    async with get_tenant_async_session(organization.database_name) as tenant_db:
        try:
            if not is_org_owner:
                admin = await get_project_admin(tenant_db=tenant_db, user_id=user_id, project_id=project_id)
                if not admin:
                    raise HTTPException(status_code=403, detail="Only project admin can provide access")

            # Check Project Exists
            project = await check_project_active(tenant_db=tenant_db, organization_id=organization_id, project_id=project_id)

            if not project:
                raise HTTPException(status_code=404, detail="Project not found")

            # Remove duplicate ids from request
            requested_user_ids = list(set(access_user.user_ids))

            # Check organization membership
            org_members = await get_org_members_by_user_ids(db=parent_db, organization_id=organization_id, user_ids=requested_user_ids)

            org_members = set(org_members)

            invalid_users = [
                uid for uid in requested_user_ids
                if uid not in org_members
            ]

            if invalid_users:
                raise HTTPException(status_code=400, detail=f"Users not in organization: {invalid_users}")

            # Check already existing project members
            existing_members = await get_existing_project_members(
                tenant_db=tenant_db,
                project_id=project_id,
                user_ids=requested_user_ids
            )

            existing_members = set(existing_members)

            new_users = [
                uid for uid in requested_user_ids
                if uid not in existing_members
            ]

            if not new_users:
                raise HTTPException(status_code=400, detail="All users already have project access")

            # Add users
            await add_users_to_project(tenant_db=tenant_db, project_id=project_id, user_ids=new_users)
            await tenant_db.commit()

            return {
                "msg": "Project access granted successfully",
                "added_users": new_users
            }
        except HTTPException:
            raise
        except Exception as e:
            await tenant_db.rollback()
            raise HTTPException(status_code=500, detail=str(e))
        

async def revoke_project_access(user_id, organization_id, project_id, revoke_user, parent_db):
    organization = await get_organization_by_id(db=parent_db, organization_id=organization_id)
    if not organization:
        raise HTTPException(status_code=404, detail="Organization not found")

    # Org OWNERs can always manage project access without needing project-admin role
    is_org_owner = await get_org_owner(db=parent_db, user_id=user_id, organization_id=organization_id)
    
    async with get_tenant_async_session(organization.database_name) as tenant_db:
        try:

            # Check Project Admin
            if not is_org_owner:
                admin = await get_project_admin(tenant_db=tenant_db, user_id=user_id, project_id=project_id)
                if not admin:
                    raise HTTPException(status_code=403, detail="Only project admin can revoke access")

            # Check Project Exists
            project = await check_project_active(tenant_db=tenant_db, organization_id=organization_id, project_id=project_id)

            if not project:
                raise HTTPException(status_code=404, detail="Project not found")

            # Remove duplicates
            requested_user_ids = list(set(revoke_user.user_ids))

            # Check existing project members
            existing_members = await get_existing_project_members(tenant_db=tenant_db, project_id=project_id, user_ids=requested_user_ids)

            existing_members = set(existing_members)

            if not existing_members:
                raise HTTPException(status_code=400, detail="Users do not have project access")

            # Prevent removing self admin
            if user_id in existing_members:
                raise HTTPException(status_code=400, detail="Project admin cannot remove their own access")

            skipped_users = [uid for uid in requested_user_ids if uid not in existing_members]
            # Remove users
            await remove_users_from_project(tenant_db=tenant_db, project_id=project_id, user_ids=list(existing_members))

            await tenant_db.commit()

            return {
                "msg": "Project access revoked successfully",
                "removed_users": list(existing_members),
                "skipped_users": skipped_users
            }
        except HTTPException:
            raise
        except Exception as e:
            await tenant_db.rollback()
            raise HTTPException(status_code=500, detail=str(e))
        


async def fetch_project_members(user_id: int, organization_id: int, project_id: int, parent_db: AsyncSession):

    organization = await get_organization_by_id(db=parent_db, organization_id=organization_id)
    if not organization:
        raise HTTPException(status_code=404, detail="Organization not found")

    # Org OWNERs can always view project members even if not added as project admin
    is_org_owner = await get_org_owner(db=parent_db, user_id=user_id, organization_id=organization_id)

    async with get_tenant_async_session(organization.database_name) as tenant_db:   
        if not is_org_owner:
            admin = await get_project_admin(tenant_db=tenant_db, user_id=user_id, project_id=project_id)
            if not admin:
                raise HTTPException(status_code=403, detail="Only project admin can view members")

        project = await check_project_active(tenant_db=tenant_db, organization_id=organization_id, project_id=project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")

        members = await get_project_members_with_users(
            tenant_db=tenant_db,
            parent_db=parent_db,
            project_id=project_id
        )
        return project.project_name, members