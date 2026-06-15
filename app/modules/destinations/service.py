from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.modules.destinations.schemas import CreateDestination, UpdateDestination
from app.modules.destinations import repository
from app.modules.connections import repository as conn_repo
from app.tasks.delivery import invalidate_connections_cache



_SENSITIVE_KEYS = {"secret", "password", "token", "value"}


def _mask_auth_config(auth_config: dict | None) -> dict | None:
    if not auth_config:
        return auth_config
    return {k: ("****" if k in _SENSITIVE_KEYS else v) for k, v in auth_config.items()}


def create_destination_response(dest) -> dict:
    return {
        "id":               dest.id,
        "project_id":       dest.project_id,
        "destination_name": dest.destination_name,
        "destination_url":  dest.destination_url,
        "destination_type": dest.destination_type,
        "description":      dest.description,
        "auth_type":        dest.auth_type,
        "auth_config":      _mask_auth_config(dest.auth_config),
        "is_active":        dest.is_active,
        "created_by":       dest.created_by,
        "created_at":       dest.created_at,
    }


async def create_destination(db: AsyncSession, project_id: int, user_id: int, payload: CreateDestination):
    dest = await repository.create_destination(
        db,
        project_id=project_id,
        destination_name=payload.destination_name,
        destination_url=str(payload.destination_url),
        description=payload.description,
        auth_type=payload.auth_type,
        auth_config=payload.auth_config,
        created_by=user_id,
    )
    return create_destination_response(dest)


async def list_destinations(db: AsyncSession, project_id: int, user_id: int,
                            page: int = 1, per_page: int = 10, is_active: bool | None = None):
    dests = await repository.list_destinations(db, project_id, page, per_page, is_active)
    total = await repository.count_destinations(db, project_id, is_active)
    return {
        "items":    [create_destination_response(d) for d in dests],
        "total":    total,
        "page":     page,
        "per_page": per_page,
    }


async def get_destination(db: AsyncSession, project_id: int, destination_id: int, user_id: int):
    dest = await repository.get_destination_by_id(db, destination_id, project_id)
    if not dest:
        raise HTTPException(status_code=404, detail="Destination not found")
    return create_destination_response(dest)


async def update_destination(db: AsyncSession, project_id: int, destination_id: int,
                             user_id: int, payload: UpdateDestination):
    dest = await repository.get_destination_by_id(db, destination_id, project_id)
    if not dest:
        raise HTTPException(status_code=404, detail="Destination not found")

    update_data = payload.model_dump(exclude_unset=True)
    if not update_data:
        raise HTTPException(status_code=400, detail="No fields provided for update")

    if "destination_url" in update_data and update_data["destination_url"]:
        update_data["destination_url"] = str(update_data["destination_url"])

    dest = await repository.update_destination(db, dest, update_data)
    source_ids = await conn_repo.get_source_ids_by_destination(db, destination_id)
    for source_id in source_ids:
        await invalidate_connections_cache(source_id)
    return create_destination_response(dest)


async def delete_destination(db: AsyncSession, project_id: int, destination_id: int, user_id: int):
    dest = await repository.get_destination_by_id(db, destination_id, project_id)
    if not dest:
        raise HTTPException(status_code=404, detail="Destination not found")
    await repository.delete_destination(db, dest)
    source_ids = await conn_repo.get_source_ids_by_destination(db, destination_id)
    for source_id in source_ids:
        await invalidate_connections_cache(source_id)
    return {"message": "Destination deleted successfully"}


async def toggle_destination(db: AsyncSession, project_id: int, destination_id: int, user_id: int):
    dest = await repository.get_destination_by_id(db, destination_id, project_id)
    if not dest:
        raise HTTPException(status_code=404, detail="Destination not found")
    dest = await repository.toggle_destination(db, dest)

    # Bust the connection cache for every source that routes to this destination,
    # so the next delivery picks up the updated is_active state immediately.
    source_ids = await conn_repo.get_source_ids_by_destination(db, destination_id)
    for source_id in source_ids:
        await invalidate_connections_cache(source_id)

    return {
        "is_active": dest.is_active,
        "message":   "Destination resumed" if dest.is_active else "Destination paused",
    }

