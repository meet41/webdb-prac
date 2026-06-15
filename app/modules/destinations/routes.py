from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from app.dependencies import get_current_user, get_tenant_db_for_project
from app.modules.destinations.schemas import (
    CreateDestination, UpdateDestination, PaginatedDestination, ResponseOfDestination,
)
from app.modules.destinations.service import (
    create_destination, list_destinations, get_destination,
    update_destination, delete_destination, toggle_destination,
)

router = APIRouter(prefix="/projects/{project_id}/destinations", tags=["Destinations"])


@router.post("", response_model=ResponseOfDestination, status_code=201)
async def create_destination_route(
    project_id: int,
    payload: CreateDestination,
    db: AsyncSession = Depends(get_tenant_db_for_project),
    current_user:int = Depends(get_current_user),
):
    return await create_destination(db=db, project_id=project_id, user_id=current_user, payload=payload)


@router.get("", response_model=PaginatedDestination)
async def list_destinations_route(
    project_id: int,
    page: int = Query(1, ge=1),
    per_page: int = Query(10, le=500),
    is_active: bool | None = None,
    db: AsyncSession = Depends(get_tenant_db_for_project),
    current_user: int = Depends(get_current_user),
):
    return await list_destinations(db=db, project_id=project_id, user_id=current_user,
                                   page=page, per_page=per_page, is_active=is_active)


@router.get("/{destination_id}", response_model=ResponseOfDestination)
async def get_destination_route(
    project_id: int,
    destination_id: int,
    db: AsyncSession = Depends(get_tenant_db_for_project),
    current_user: int = Depends(get_current_user),
):
    return await get_destination(db=db, project_id=project_id,
                                 destination_id=destination_id, user_id=current_user)


@router.patch("/{destination_id}", response_model=ResponseOfDestination)
async def update_destination_route(
    project_id: int,
    destination_id: int,
    payload: UpdateDestination,
    db: AsyncSession = Depends(get_tenant_db_for_project),
    current_user: int = Depends(get_current_user),
):
    return await update_destination(db=db, project_id=project_id, destination_id=destination_id,
                                    user_id=current_user, payload=payload)


@router.delete("/{destination_id}")
async def delete_destination_route(
    project_id: int,
    destination_id: int,
    db: AsyncSession = Depends(get_tenant_db_for_project),
    current_user: int = Depends(get_current_user),
):
    return await delete_destination(db=db, project_id=project_id,
                                    destination_id=destination_id, user_id=current_user)


@router.post("/{destination_id}/toggle")
async def toggle_destination_route(
    project_id: int,
    destination_id: int,
    db: AsyncSession = Depends(get_tenant_db_for_project),
    current_user: int = Depends(get_current_user),
):
    return await toggle_destination(db=db, project_id=project_id,
                                    destination_id=destination_id, user_id=current_user)
