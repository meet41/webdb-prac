from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.modules.destinations.models import Destination


async def create_destination(
    db: AsyncSession,
    project_id: int,
    destination_name: str,
    destination_url: str,
    description: str | None,
    auth_type: str,
    auth_config: dict | None,
    created_by: int,
) -> Destination:
    dest = Destination(
        project_id=project_id,
        destination_name=destination_name,
        destination_url=destination_url,
        description=description,
        auth_type=auth_type,
        auth_config=auth_config,
        created_by=created_by,
    )
    db.add(dest)
    await db.commit()
    await db.refresh(dest)
    return dest


async def get_destination_by_id(
    db: AsyncSession, destination_id: int, project_id: int
) -> Destination | None:
    result = await db.execute(
        select(Destination).where(
            Destination.id == destination_id, 
            Destination.project_id == project_id
        )
    )
    return result.scalar_one_or_none()


async def list_destinations(
    db: AsyncSession,
    project_id: int,
    page: int = 1,
    per_page: int = 10,
    is_active: bool | None = None,
) -> list[Destination]:
    query = select(Destination).where(Destination.project_id == project_id)
    if is_active is not None:
        query = query.where(Destination.is_active == is_active)
    
    query = query.offset((page - 1) * per_page).limit(per_page)
    result = await db.execute(query)
    return result.scalars().all()


async def count_destinations(
    db: AsyncSession, project_id: int, is_active: bool | None = None
) -> int:
    query = select(func.count()).select_from(Destination).where(Destination.project_id == project_id)
    if is_active is not None:
        query = query.where(Destination.is_active == is_active)
    
    result = await db.execute(query)
    return result.scalar()


async def update_destination(
    db: AsyncSession, dest: Destination, update_data: dict
) -> Destination:
    for key, value in update_data.items():
        setattr(dest, key, value)
    await db.commit()
    await db.refresh(dest)
    return dest


async def delete_destination(db: AsyncSession, dest: Destination) -> None:
    await db.delete(dest)
    await db.commit()


async def toggle_destination(db: AsyncSession, dest: Destination) -> Destination:
    # Since is_active is a Boolean in your model, we can just invert it
    dest.is_active = not dest.is_active
    await db.commit()
    await db.refresh(dest)
    return dest