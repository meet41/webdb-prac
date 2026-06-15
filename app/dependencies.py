from fastapi import HTTPException, status, Depends,  Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession
from datetime import datetime
from sqlalchemy import select
from collections.abc import AsyncGenerator
from app.core.db.parent_db import get_db
from app.core.db.tenant_db import get_tenant_db_session
from app.modules.organizations.models import Organizations, OrganizationMembers
from app.modules.auth.service import get_user_from_access_token, refresh_access_token
from app.security import decode_token_allow_expired


async def get_current_user(request: Request,db: AsyncSession = Depends(get_db)):
    access_token = request.cookies.get("access_token")
    if not access_token:
        raise HTTPException(status_code=401,detail="Not authenticated")

    try:
        decode_token_allow_expired(access_token)
        try:
            user = await get_user_from_access_token(db,access_token,)
            return user.id

        except HTTPException as exc:
            if exc.detail != "Access token expired or invalid":
                raise
            refresh_data = await refresh_access_token(db,access_token)
            request.state.new_access_token = refresh_data["access_token"]
            return refresh_data["session"].user_id
    except HTTPException as exc:
        if exc.detail == "REFRESH_TOKEN_EXPIRED":
            request.state.token_expired = True
            return None
        if exc.detail in ["SESSION_NOT_FOUND","TOKEN_MISMATCH","INVALID_TOKEN","INVALID_TOKEN_TYPE"]:
            request.state.token_expired = True
            return None
        raise

    except Exception:
        raise HTTPException(status_code=401,detail="Authentication failed")




async def _resolve_user_org(user_id: int, parent_db: AsyncSession) -> Organizations:
    """Look up the organization for the current user via the parent (platform) DB."""

    # FIX: guard against unauthenticated requests — return 401 not 403
    if not user_id:
        raise HTTPException(status_code=401, detail="Not authenticated")

    member_result = await parent_db.execute(
        select(OrganizationMembers).where(OrganizationMembers.user_id == user_id)
    )
    membership = member_result.scalars().first()
    if not membership:
        raise HTTPException(status_code=403, detail="User does not belong to any organization")

    org_result = await parent_db.execute(
        select(Organizations).where(
            Organizations.id == membership.organization_id,
            Organizations.is_active == True
        )
    )
    org = org_result.scalar_one_or_none()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    if org.db_status != "READY":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Organization database is not ready yet"
        )
    return org



async def get_org_for_project(project_id: int,current_user: int = Depends(get_current_user),parent_db: AsyncSession = Depends(get_db),) -> Organizations:
    member_result = await parent_db.execute(
        select(OrganizationMembers).where(OrganizationMembers.user_id == current_user)
    )
    memberships = member_result.scalars().all()
    if not memberships:
        raise HTTPException(status_code=403, detail="User does not belong to any organization")

    for membership in memberships:
        org_result = await parent_db.execute(
            select(Organizations).where(
                Organizations.id        == membership.organization_id,
                Organizations.is_active == True,
            )
        )
        org = org_result.scalar_one_or_none()
        if not org:
            continue

        from app.modules.projects.models import Projects
        async for tenant_session in get_tenant_db_session(org.database_name):
            project_result = await tenant_session.execute(
                select(Projects).where(Projects.id == project_id)
            )
            project = project_result.scalar_one_or_none()
            if project:
                return org

    raise HTTPException(status_code=404, detail="Project not found for this user")



async def get_tenant_db(
    current_user: int = Depends(get_current_user),
    parent_db: AsyncSession = Depends(get_db),
) -> AsyncGenerator[AsyncSession, None]:
    """Dependency that yields a SQLAlchemy session pointing to the caller's tenant DB."""
    org = await _resolve_user_org(current_user, parent_db)
    async for session in get_tenant_db_session(org.database_name):
        yield session

async def get_org_for_user(
    current_user: int = Depends(get_current_user),
    parent_db: AsyncSession = Depends(get_db),
) -> Organizations:
    """Dependency that returns the Organisation object for the current user."""
    return await _resolve_user_org(current_user, parent_db)


async def get_tenant_db_for_project(
    project_id: int,
    current_user: int = Depends(get_current_user),
    parent_db: AsyncSession = Depends(get_db),
) -> AsyncGenerator[AsyncSession, None]:
    """
    Dependency that yields the caller's tenant DB session, but ALSO verifies
    that the current user is a member of `project_id` (org OWNERs are
    implicitly allowed to access every project in their org).

    Use this on any route under /projects/{project_id}/... that should only
    be visible to users who actually belong to that project
    (issues, connections, sources, destinations, etc).
    """
    from app.modules.projects.models import Projects, ProjectMembers

    org = await _resolve_user_org(current_user, parent_db)

    member_result = await parent_db.execute(
        select(OrganizationMembers).where(
            OrganizationMembers.user_id == current_user,
            OrganizationMembers.organization_id == org.id,
        )
    )
    membership = member_result.scalar_one_or_none()
    is_org_owner = bool(membership and membership.role == "OWNER")

    async for session in get_tenant_db_session(org.database_name):
        project_result = await session.execute(
            select(Projects).where(
                Projects.id == project_id,
                Projects.organization_id == org.id,
                Projects.is_active == True,
            )
        )
        project = project_result.scalar_one_or_none()
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")

        if not is_org_owner:
            pm_result = await session.execute(
                select(ProjectMembers).where(
                    ProjectMembers.project_id == project_id,
                    ProjectMembers.user_id == current_user,
                )
            )
            if not pm_result.scalar_one_or_none():
                raise HTTPException(
                    status_code=403,
                    detail="You do not have access to this project",
                )

        yield session