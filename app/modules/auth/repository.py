from datetime import datetime
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession
from app.modules.auth.models import Users, SessionToken
from app.modules.organizations.models import Organizations, OrganizationMembers
import hashlib
from sqlalchemy import select

# ─── USER
async def get_user_by_email(db: AsyncSession, email: str):
    result = await db.execute(select(Users).where(Users.email == email))
    return result.scalar_one_or_none()


async def get_user_by_id(db: AsyncSession, user_id: int):
    return await db.get(Users, user_id)


async def save_user(db: AsyncSession, user: Users):
    """Pushes a new user record or registers modifications to the current transaction."""
    db.add(user)
    await db.flush()
    await db.refresh(user)
    return user


# ─── SESSION TOKEN
async def get_session_by_access_token(db: AsyncSession, access_token: str):
    """Find session by access_token string."""
    # result = await db.execute(select(SessionToken).where(SessionToken.access_token == access_token))
    # return result.scalar_one_or_none()
    token_hash = hashlib.sha256(access_token.encode()).hexdigest()
    result = await db.execute(select(SessionToken).where(SessionToken.access_token_hash == token_hash))
    return result.scalar_one_or_none()


async def get_session_by_refresh_token(db: AsyncSession, refresh_token: str):
    """Find session by refresh_token string."""
    result = await db.execute(select(SessionToken).where(SessionToken.refresh_token == refresh_token))
    return result.scalar_one_or_none()


async def get_sessions_by_user_id(db: AsyncSession, user_id: int):
    """Get all sessions for a user (multiple devices)."""
    result = await db.execute(select(SessionToken).where(SessionToken.user_id == user_id))
    return result.scalars().all()


async def save_session(db: AsyncSession, session: SessionToken):
    """Pushes a new session into the database record track."""
    db.add(session)
    await db.flush()
    await db.refresh(session)
    return session


async def delete_session_by_id(db: AsyncSession, session_id: int):
    """Removes a single specific session row item by its index key."""
    await db.execute(delete(SessionToken).where(SessionToken.id == session_id))
    await db.flush()


async def delete_all_user_sessions(db: AsyncSession, user_id: int):
    """Removes all open session instances mapped to a specific user id."""
    await db.execute(delete(SessionToken).where(SessionToken.user_id == user_id))
    await db.flush()


async def delete_session_by_access_token(db: AsyncSession, access_token: str):
    """Delete session by access_token."""
    token_hash = hashlib.sha256(access_token.encode()).hexdigest()
    await db.execute(delete(SessionToken).where(SessionToken.access_token_hash == token_hash))
    await db.flush()


async def delete_session_by_refresh_token(db: AsyncSession, refresh_token: str):
    """Delete session by refresh_token."""
    await db.execute(delete(SessionToken).where(SessionToken.refresh_token == refresh_token))
    await db.flush()

# ─── ORGANIZATION ACCESS
async def get_any_owned_org(db: AsyncSession, user_id: int):
    stmt = select(Organizations).where(
        Organizations.owner_user_id == user_id,
        Organizations.is_active == True
    ).limit(1)
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


# CHANGE THIS in get_any_membership
async def get_any_membership(db: AsyncSession, user_id: int):
    """Find any org membership for this user (active orgs only)."""
    stmt = (
        select(OrganizationMembers)
        .join(Organizations, Organizations.id == OrganizationMembers.organization_id)
        .where(
            OrganizationMembers.user_id == user_id,
            Organizations.is_active == True
        )
        .limit(1)
    )
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def get_primary_org_context(db: AsyncSession, user_id: int):
    '''Checks if ownership first, then membership, then returns None context if no org access found.'''
    owned_org = await get_any_owned_org(db, user_id)
    if owned_org:
        return {
            "org_id": owned_org.id,
            "db_name": owned_org.database_name,
            "role": "owner",
        }

    membership = await get_any_membership(db, user_id)
    if membership:
        organization = await db.get(Organizations, membership.organization_id)
        if organization:
            return {
                "org_id": organization.id,
                "db_name": organization.database_name,
                "role": membership.role,
            }

    return {
        "org_id": None,
        "db_name": None,
        "role": None,
    }
