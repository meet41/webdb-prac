from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.modules.connections.models import Connection
from app.modules.connections.schemas import CreateConnection, UpdateConnection
from app.modules.connections.repository import (
    create_connection as repo_create,
    get_connection_by_id,
    list_connections as repo_list,
    count_connections,
    update_connection as repo_update,
    delete_connection as repo_delete,
    toggle_connection as repo_toggle,
)
from app.modules.webhook_ingestion.cache import invalidate_connections_cache


def connection_response(conn: Connection):
    return {
        "id":              conn.id,
        "project_id":      conn.project_id,
        "connection_name": conn.connection_name,
        "source_id":       conn.source_id,
        "destination_id":  conn.destination_id,
        "is_active":       conn.is_active,
        "created_by":      conn.created_by,
        "created_at":      conn.created_at,
        "rules":           conn.rules,
    }


async def create_connection(db: AsyncSession, project_id: int, user_id: int, payload: CreateConnection):
    conn = await repo_create(
        db,
        project_id=project_id,
        connection_name=payload.connection_name,
        source_id=payload.source_id,
        destination_id=payload.destination_id,
        created_by=user_id,
        rules=payload.rules.model_dump() if payload.rules else None,
    )
    return connection_response(conn)


async def list_connections(db: AsyncSession, project_id: int, user_id: int,
                            page: int = 1, per_page: int = 10, is_active: bool | None = None):
    conns = await repo_list(db, project_id, page, per_page, is_active)
    total = await count_connections(db, project_id, is_active)
    return {
        "items":    [connection_response(c) for c in conns],
        "total":    total,
        "page":     page,
        "per_page": per_page,
    }


async def get_connection(db: AsyncSession, project_id: int, connection_id: int, user_id: int):
    conn = await get_connection_by_id(db, connection_id, project_id)
    if not conn:
        raise HTTPException(status_code=404, detail="Connection not found")
    return connection_response(conn)


async def update_connection(db: AsyncSession, project_id: int, connection_id: int,
                             user_id: int, payload: UpdateConnection):
    conn = await get_connection_by_id(db, connection_id, project_id)
    if not conn:
        raise HTTPException(status_code=404, detail="Connection not found")
    update_data = payload.model_dump(exclude_unset=True)
    if not update_data:
        raise HTTPException(status_code=400, detail="No fields provided for update")
    conn = await repo_update(db, conn, update_data)
    await invalidate_connections_cache(conn.source_id)
    return connection_response(conn)


async def delete_connection(db: AsyncSession, project_id: int, connection_id: int, user_id: int):
    conn = await get_connection_by_id(db, connection_id, project_id)
    if not conn:
        raise HTTPException(status_code=404, detail="Connection not found")
    source_id = conn.source_id
    await repo_delete(db, conn)
    await invalidate_connections_cache(source_id)
    return {"message": "Connection deleted successfully"}


async def toggle_connection(db: AsyncSession, project_id: int, connection_id: int, user_id: int):
    conn = await get_connection_by_id(db, connection_id, project_id)
    if not conn:
        raise HTTPException(status_code=404, detail="Connection not found")
    conn = await repo_toggle(db, conn)
    await invalidate_connections_cache(conn.source_id)
    return {
        "is_active": conn.is_active,
        "message":   "Connection resumed" if conn.is_active else "Connection paused",
    }