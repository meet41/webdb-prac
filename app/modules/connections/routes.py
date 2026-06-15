from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from app.dependencies import get_current_user, get_tenant_db_for_project
from app.modules.connections.schemas import (
    CreateConnection, UpdateConnection, ResponseOfConnection, PaginatedConnection,
)
from app.modules.connections.service import (
    create_connection, list_connections, get_connection,
    update_connection, delete_connection, toggle_connection,
)

router = APIRouter(prefix="/projects/{project_id}/connections", tags=["Connections"])


@router.post("", response_model=ResponseOfConnection, status_code=201)
async def create_connection_route(
    project_id: int,
    payload: CreateConnection,
    db: AsyncSession = Depends(get_tenant_db_for_project),
    current_user:int = Depends(get_current_user),
):
    return await create_connection(db=db, project_id=project_id, user_id=current_user, payload=payload)


@router.get("", response_model=PaginatedConnection)
async def list_connections_route(
    project_id: int,
    page: int = Query(1, ge=1),
    per_page: int = Query(10, le=500),
    is_active: bool | None = None,
    db: AsyncSession = Depends(get_tenant_db_for_project),
    current_user: int = Depends(get_current_user),
):
    return await list_connections(db=db, project_id=project_id, user_id=current_user,
                                  page=page, per_page=per_page, is_active=is_active)


@router.get("/{connection_id}", response_model=ResponseOfConnection)
async def get_connection_route(
    project_id: int,
    connection_id: int,
    db: AsyncSession = Depends(get_tenant_db_for_project),
    current_user: int = Depends(get_current_user),
):
    return await get_connection(db=db, project_id=project_id, connection_id=connection_id, user_id=current_user)


@router.patch("/{connection_id}", response_model=ResponseOfConnection)
async def update_connection_route(
    project_id: int,
    connection_id: int,
    payload: UpdateConnection,
    db: AsyncSession = Depends(get_tenant_db_for_project),
    current_user: int = Depends(get_current_user),
):
    return await update_connection(db=db, project_id=project_id, connection_id=connection_id,
                                   user_id=current_user, payload=payload)


@router.delete("/{connection_id}")
async def delete_connection_route(
    project_id: int,
    connection_id: int,
    db: AsyncSession = Depends(get_tenant_db_for_project),
    current_user: int = Depends(get_current_user),
):
    return await delete_connection(db=db, project_id=project_id, connection_id=connection_id, user_id=current_user)


@router.post("/{connection_id}/toggle")
async def toggle_connection_route(
    project_id: int,
    connection_id: int,
    db: AsyncSession = Depends(get_tenant_db_for_project),
    current_user: int = Depends(get_current_user),
):
    return await toggle_connection(db=db, project_id=project_id, connection_id=connection_id, user_id=current_user)
