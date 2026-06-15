from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.modules.projects.models import ProjectMembers

async def create_project_member(tenant_db:AsyncSession,project_id:int,user_id:int,role:str="MEMBER"):
    project_member=ProjectMembers(
        project_id=project_id,
        user_id=user_id,
        role=role
    )
    tenant_db.add(project_member)
    await tenant_db.flush()
    await tenant_db.refresh(project_member)
    return project_member

async def check_existing_project_member(tenant_db:AsyncSession,project_id:int,user_id:int):
    result=await tenant_db.execute(select(ProjectMembers).where(ProjectMembers.project_id==project_id,ProjectMembers.user_id==user_id))
    return result.scalars().first()


async def remove_all_project_members(tenant_db: AsyncSession, user_id: int):
    from sqlalchemy import delete
    await tenant_db.execute(
        delete(ProjectMembers).where(ProjectMembers.user_id == user_id)
    )
    await tenant_db.flush()