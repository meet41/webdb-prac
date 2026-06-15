from sqlalchemy import select, update, delete, func
from sqlalchemy.ext.asyncio import AsyncSession
from datetime import datetime, timezone
from app.modules.organizations.models import Organizations, OrganizationMembers
from app.modules.auth.models import Users
from app.modules.projects.models import ProjectMembers, Projects
from app.core.db.tenant_db import get_tenant_async_session



async def get_organization_by_id(db: AsyncSession, organization_id: int):
    result = await db.execute(select(Organizations).where(
    Organizations.id == organization_id,
    Organizations.is_active == True
    ))
    return result.scalar_one_or_none()


async def get_org_owner(db: AsyncSession, user_id: int, organization_id: int):
    query = select(OrganizationMembers).where(
        OrganizationMembers.organization_id == organization_id,
        OrganizationMembers.user_id == user_id,
        OrganizationMembers.role == "OWNER"
    )
    result = await db.execute(query)
    return result.scalar_one_or_none()

async def get_org_member(db: AsyncSession, user_id: int, organization_id: int):
    query = select(OrganizationMembers).join(Organizations, OrganizationMembers.organization_id == Organizations.id).where(
            OrganizationMembers.organization_id == organization_id,
            OrganizationMembers.user_id == user_id,
            Organizations.is_active == True
    )
    result = await db.execute(query)
    return result.scalar_one_or_none()

async def get_project_admin(tenant_db: AsyncSession, user_id: int, project_id: int):
    query = select(ProjectMembers).where(
        ProjectMembers.project_id == project_id,
        ProjectMembers.user_id == user_id,
        ProjectMembers.role == "admin"
    )

    result = await tenant_db.execute(query)
    return result.scalar_one_or_none()

async def get_user_by_id(user_id, parent_db:AsyncSession):
    query = select(Users).where(Users.id == user_id)
    result = await parent_db.execute(query)
    user = result.scalar_one_or_none()
    return user

async def get_org_detail_by_id(organization_id, parent_db:AsyncSession):
    query = select(Organizations).where(
    Organizations.id == organization_id,
    Organizations.is_active == True
)

    result = await parent_db.execute(query)
    org = result.scalar_one_or_none()
    return org


async def get_project_member(tenant_db: AsyncSession, user_id: int, project_id: int):
    query = select(ProjectMembers).where(
        ProjectMembers.project_id == project_id,
        ProjectMembers.user_id == user_id
    )
    result = await tenant_db.execute(query)
    return result.scalar_one_or_none()

async def check_org_active(db: AsyncSession, organization_id: int):
    query = select(Organizations).where(
        Organizations.id == organization_id,
        Organizations.is_active == True
    )
    result = await db.execute(query)
    return result.scalar_one_or_none()


async def check_project_active(tenant_db: AsyncSession, organization_id: int, project_id: int):
    query = select(Projects).where(
        Projects.id == project_id,
        Projects.organization_id == organization_id,
        Projects.is_active == True
    )
    result = await tenant_db.execute(query)
    return result.scalar_one_or_none()



async def get_user_projects(tenant_db: AsyncSession, user_id: int, organization_id: int, limit: int = 20, offset: int = 0):
    query = (
        select(Projects)
        .join(
            ProjectMembers,
            Projects.id == ProjectMembers.project_id
        )
        .where(
            Projects.is_active == True,
            ProjectMembers.user_id == user_id,
            Projects.organization_id == organization_id
        )
        .order_by(Projects.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    result = await tenant_db.execute(query)
    return result.scalars().all()


async def get_all_org_projects(tenant_db: AsyncSession, organization_id: int, limit: int = 20, offset: int = 0):
    """Return all active projects in an org — used by org owners who can see every project."""
    query = (
        select(Projects)
        .where(
            Projects.is_active == True,
            Projects.organization_id == organization_id
        )
        .order_by(Projects.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    result = await tenant_db.execute(query)
    return result.scalars().all()


async def create_new_project(tenant_db: AsyncSession, project_name: str, user_id: int, organization_id: int):
    new_project = Projects(
        project_name=project_name,
        created_by=user_id,
        organization_id=organization_id
    )

    tenant_db.add(new_project)
    await tenant_db.flush()
    await tenant_db.refresh(new_project)
    return new_project

async def get_project_by_name(tenant_db: AsyncSession, organization_id: int, project_name: str):
    query = select(Projects).where(
        Projects.organization_id == organization_id,
        Projects.project_name == project_name,
        Projects.is_active == True
    )
    result = await tenant_db.execute(query)
    return result.scalar_one_or_none()


async def add_project_admin(tenant_db: AsyncSession, project_id: int, user_id: int):
    project_member = ProjectMembers(
        project_id=project_id,
        user_id=user_id,
        role="admin"
    )

    tenant_db.add(project_member)
    await tenant_db.flush()
    return project_member



async def soft_delete_project(tenant_db: AsyncSession, organization_id: int, project_id: int):
    query = (
        update(Projects)
        .where(
            Projects.id == project_id,
            Projects.organization_id == organization_id,
            Projects.is_active == True
        )
        .values(
            is_active=False,
            deleted_at=datetime.now(timezone.utc)
        )
    )
    await tenant_db.execute(query)
    # await tenant_db.commit()


async def update_project_name(tenant_db: AsyncSession, organization_id: int, project_id: int, project_name: str):
    query = (
        update(Projects)
        .where(
            Projects.id == project_id,
            Projects.organization_id == organization_id,
            Projects.is_active == True
        )
        .values(
            project_name=project_name,
            updated_at=datetime.now(timezone.utc)
        )
    )
    await tenant_db.execute(query)
    # await tenant_db.commit()



async def get_org_members_by_user_ids(
    db: AsyncSession,
    organization_id: int,
    user_ids: list[int]
):
    query = select(OrganizationMembers.user_id).where(
        OrganizationMembers.organization_id == organization_id,
        OrganizationMembers.user_id.in_(user_ids)
    )
    result = await db.execute(query)
    return result.scalars().all()


async def get_existing_project_members(
    tenant_db: AsyncSession,
    project_id: int,
    user_ids: list[int]
):
    query = select(ProjectMembers.user_id).where(
        ProjectMembers.project_id == project_id,
        ProjectMembers.user_id.in_(user_ids)
    )
    result = await tenant_db.execute(query)
    return result.scalars().all()


async def add_users_to_project(
    tenant_db: AsyncSession,
    project_id: int,
    user_ids: list[int]
):

    members = [
        ProjectMembers(
            project_id=project_id,
            user_id=user_id,
            role="developer"
        )
        for user_id in user_ids
    ]

    tenant_db.add_all(members)
    await tenant_db.flush()
    return members


async def remove_users_from_project(tenant_db: AsyncSession, project_id: int, user_ids: list[int]):
    query = (
        delete(ProjectMembers)
        .where(
            ProjectMembers.project_id == project_id,
            ProjectMembers.user_id.in_(user_ids),
            ProjectMembers.role != "admin"
        )
    )
    await tenant_db.execute(query)


async def get_project_members_with_users(parent_db: AsyncSession, tenant_db: AsyncSession, project_id: int):
    # Step 1: get all members from tenant DB
    members_query = select(ProjectMembers).where(
        ProjectMembers.project_id == project_id
    )
    members_result = await tenant_db.execute(members_query)
    members = members_result.scalars().all()

    if not members:
        return []

    # Step 2: get user details from parent DB
    user_ids = [m.user_id for m in members]
    users_query = select(Users).where(Users.id.in_(user_ids))
    users_result = await parent_db.execute(users_query)
    users_map = {u.id: u for u in users_result.scalars().all()}

    # Step 3: combine
    return [
        {
            "member_id": m.id,
            "user_id": m.user_id,
            "name": users_map[m.user_id].name if m.user_id in users_map else f"User {m.user_id}",
            "email": users_map[m.user_id].email if m.user_id in users_map else "—",
            "role": m.role,
            "joined_at": m.created_at.strftime("%d %b %Y") if m.created_at else "—"
        }
        for m in members
    ]


async def count_total_projects(organization_id: int, db: AsyncSession):
    # Quick helper to get total count    
    organization = await get_organization_by_id(db=db, organization_id=organization_id)
    if not organization:
        return 0
    async with get_tenant_async_session(organization.database_name) as tenant_db:
        result = await tenant_db.execute(select(func.count(Projects.id)).where(Projects.organization_id == organization_id, Projects.is_active == True))
        return result.scalar()