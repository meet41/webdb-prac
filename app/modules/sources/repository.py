from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.modules.sources.models import Source
from app.modules.projects.models import Projects
from app.modules.connections.models import Connection


async def get_project_by_id(db: AsyncSession, project_id: int):
    result = await db.execute(select(Projects).where(Projects.id == project_id))
    return result.scalar_one_or_none()


async def create_source(
    db: AsyncSession,
    project_id: int,
    source_name: str,
    source_token: str,
    description: str | None,
    auth_type: str,
    auth_config: dict | None,
    created_by: int,
    event_id_path: str | None = None,
):
    source = Source(
        project_id=project_id,
        source_name=source_name,
        source_token=source_token,
        description=description,
        auth_type=auth_type,
        auth_config=auth_config,
        created_by=created_by,
        event_id_path=event_id_path,
    )
    db.add(source)
    await db.commit()
    await db.refresh(source)
    return source


async def get_source_by_id(db: AsyncSession, source_id: int, project_id: int):
    result = await db.execute(select(Source).where(Source.id == source_id, Source.project_id == project_id))
    return result.scalar_one_or_none()


async def get_source_by_token(db: AsyncSession, source_token: str) -> Source | None:
    result = await db.execute(select(Source).where(Source.source_token == source_token, Source.is_active == 1))
    return result.scalar_one_or_none()


async def list_sources(db: AsyncSession,project_id: int,page: int = 1,per_page: int = 10,is_active: bool | None = None):
    query = select(Source).where(Source.project_id == project_id)
    if is_active is not None:
        query = query.where(Source.is_active == is_active)
    query = query.offset((page - 1) * per_page).limit(per_page)
    result = await db.execute(query)
    return result.scalars().all()


async def count_sources(
    db: AsyncSession, project_id: int, is_active: bool | None = None):
    query = select(func.count()).select_from(Source).where(Source.project_id == project_id)
    if is_active is not None:
        query = query.where(Source.is_active == is_active)
    result = await db.execute(query)
    return result.scalar()


async def update_source(db: AsyncSession, source: Source, update_data: dict):
    for key, value in update_data.items():
        setattr(source, key, value)
    await db.commit()
    await db.refresh(source)
    return source


async def delete_source(db: AsyncSession, source: Source):
    await db.delete(source)
    await db.commit()


async def toggle_source(db: AsyncSession, source: Source):
    source.is_active = not source.is_active
    await db.commit()
    await db.refresh(source)
    return source

async def list_sources_with_counts(
    db: AsyncSession,
    project_id: int,
    page: int = 1,
    per_page: int = 10,
    is_active: bool | None = None,
):
    stmt = (select(Source, func.count(Connection.id).label("conn_count")).outerjoin(Connection, Source.id == Connection.source_id)
        .where(Source.project_id == project_id)
        .group_by(Source.id)
    )

    if is_active is not None:
        stmt = stmt.where(Source.is_active == is_active)

    stmt = stmt.offset((page - 1) * per_page).limit(per_page)
    result = await db.execute(stmt)
    return result.all()