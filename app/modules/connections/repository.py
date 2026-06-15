from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.modules.connections.models import Connection


async def create_connection(
    db: AsyncSession,
    project_id: int,
    connection_name: str,
    source_id: int,
    destination_id: int,
    created_by: int,
    rules: dict | None = None,
):
    conn = Connection(
        project_id=project_id,
        connection_name=connection_name,
        source_id=source_id,
        destination_id=destination_id,
        created_by=created_by,
        rules=rules,
    )
    db.add(conn)
    await db.commit()
    await db.refresh(conn)
    return conn


async def get_connection_by_id(db: AsyncSession, connection_id: int, project_id: int):
    result = await db.execute(
        select(Connection).where(
            Connection.id == connection_id,
            Connection.project_id == project_id
        )
    )
    return result.scalar_one_or_none()


async def list_connections(
    db: AsyncSession,
    project_id: int,
    page: int = 1,
    per_page: int = 10,
    is_active: bool | None = None,
):
    query = select(Connection).where(Connection.project_id == project_id)
    if is_active is not None:
        query = query.where(Connection.is_active == is_active)
    query = query.offset((page - 1) * per_page).limit(per_page)
    result = await db.execute(query)
    return result.scalars().all()


async def count_connections(
    db: AsyncSession,
    project_id: int,
    is_active: bool | None = None,
):
    query = select(func.count()).select_from(Connection).where(
        Connection.project_id == project_id
    )
    if is_active is not None:
        query = query.where(Connection.is_active == is_active)
    return (await db.execute(query)).scalar()


async def update_connection(db: AsyncSession, conn: Connection, update_data: dict):
    for key, value in update_data.items():
        setattr(conn, key, value)
    await db.commit()
    await db.refresh(conn)
    return conn


async def delete_connection(db: AsyncSession, conn: Connection):
    await db.delete(conn)
    await db.commit()


async def toggle_connection(db: AsyncSession, conn: Connection):
    conn.is_active = not conn.is_active
    await db.commit()
    await db.refresh(conn)
    return conn

async def get_source_ids_by_destination(db: AsyncSession, destination_id: int) -> list[int]:
    result = await db.execute(
        select(Connection.source_id).where(Connection.destination_id == destination_id)
    )
    return list(result.scalars().all())