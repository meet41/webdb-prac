from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
import httpx

from app.config import settings
from app.modules.auth import repository as auth_repo
from app.modules.auth.models import Users, SessionToken
from app.modules.organizations.models import Organizations
from app.modules.auth.schemas import (
    Register,
    Login,
    ChangePassword,
    GoogleUserInfo,
)
import hashlib
from app.security import (
    validate_password, hash_password, verify_password,
    create_access_token, create_refresh_token,
    decode_token, decode_token_allow_expired,
)


async def create_login_session(db: AsyncSession, user: Users):
    org_context = await auth_repo.get_primary_org_context(db, user.id)

    access_token,  access_exp  = create_access_token(user.id, org_context)
    refresh_token, refresh_exp = create_refresh_token(user.id)

    session = SessionToken(
        user_id            = user.id,
        access_token_hash       = hashlib.sha256(access_token.encode()).hexdigest(),
        refresh_token      = refresh_token,
        access_expires_at  = access_exp,
        refresh_expires_at = refresh_exp,
    )

    await auth_repo.delete_all_user_sessions(db,user.id)

    await auth_repo.save_session(db, session)
    await db.commit()
    # await db.refresh(session)
    # return session

    await db.refresh(session)
    session.raw_access_token = access_token
    return session


async def get_user_from_access_token(db: AsyncSession, access_token: str):
    """Validate access token and return user. Called when token is still valid."""
    if not access_token:
        raise HTTPException(status_code=401, detail="Access token is required")

    try:
        payload = decode_token(access_token)
    except Exception:
        raise HTTPException(status_code=401, detail="Access token expired or invalid")

    if payload.get("type") != "access":
        raise HTTPException(status_code=401, detail="Invalid token type")

    user_id = int(payload["sub"])

    session = await auth_repo.get_session_by_access_token(db, access_token)
    if not session:
        raise HTTPException(status_code=401, detail="Session not found, please login again")

    if session.user_id != user_id:
        raise HTTPException(status_code=401, detail="Token mismatch")

    user = await auth_repo.get_user_by_id(db, user_id)
    if not user:
        raise HTTPException(status_code=401, detail="User not found")

    return user


async def refresh_access_token(db: AsyncSession, access_token: str):
    if not access_token:
        raise HTTPException(status_code=401, detail="ACCESS_TOKEN_REQUIRED")

    try:
        payload = decode_token_allow_expired(access_token)
    except Exception:
        raise HTTPException(status_code=401, detail="INVALID_TOKEN")

    if payload.get("type") != "access":
        raise HTTPException(status_code=401, detail="INVALID_TOKEN_TYPE")

    try:
        user_id = int(payload["sub"])
    except Exception:
        raise HTTPException(status_code=401, detail="INVALID_TOKEN")

    # Look up by the exact access token string — correct for multi-session
    session = await auth_repo.get_session_by_access_token(db, access_token)
    if not session:
        raise HTTPException(status_code=401, detail="SESSION_NOT_FOUND")

    if session.user_id != user_id:
        raise HTTPException(status_code=401, detail="TOKEN_MISMATCH")

    # Check refresh token expiry — this is the only thing that forces re-login
    if session.refresh_expires_at < datetime.now(timezone.utc).replace(tzinfo=None):
        await auth_repo.delete_session_by_id(db, session.id)
        await db.commit()
        raise HTTPException(status_code=401, detail="REFRESH_TOKEN_EXPIRED")

    user = await auth_repo.get_user_by_id(db, user_id)
    if not user:
        raise HTTPException(status_code=401, detail="USER_NOT_FOUND")

    # Generate new access token
    org_context = await auth_repo.get_primary_org_context(db, user.id)
    new_access_token, new_access_exp = create_access_token(user.id, org_context)

    session.access_token_hash = hashlib.sha256(new_access_token.encode()).hexdigest()
    session.access_expires_at = new_access_exp

    db.add(session)
    await db.commit()
    await db.refresh(session)
    return {
        "session": session,
        "access_token": new_access_token,
    }


async def get_redirect_for_user(db: AsyncSession, user_id: int):
    owned = await auth_repo.get_any_owned_org(db, user_id)
    if owned:
        return f"/api/organization/{owned.id}/dashboard"
    joined = await auth_repo.get_any_membership(db, user_id)
    if joined:
        return "/dashboard/joined"

    # Check for pending join requests
    from app.modules.organizations.models import OrganizationJoinRequests, OrganizationMembers
    from sqlalchemy import select
    
    pending_res = await db.execute(
        select(OrganizationJoinRequests)
        .where(OrganizationJoinRequests.user_id == user_id, OrganizationJoinRequests.status == "PENDING")
    )
    if pending_res.scalars().first():
        return "/dashboard/joined"

    removed_res = await db.execute(
        select(OrganizationJoinRequests)
        .where(
            OrganizationJoinRequests.user_id == user_id,
            OrganizationJoinRequests.status.in_(["REMOVED", "REJECTED","ORG_DELETED"])
        )
    )
    if removed_res.scalars().first():
        return "/api/dashboard"
    
    soft_deleted_org_res = await db.execute(
    select(Organizations).where(
        Organizations.owner_user_id == user_id,
        Organizations.is_active == False
    )
    )
    if soft_deleted_org_res.scalars().first():
        return "/api/organization/deleted-org"


    soft_deleted_membership = await db.execute(
        select(OrganizationMembers)
        .join(Organizations, Organizations.id == OrganizationMembers.organization_id)
        .where(
            OrganizationMembers.user_id == user_id,
            Organizations.is_active == False
        )
    )
    if soft_deleted_membership.scalars().first():
        return "/dashboard/joined"

    return "/"



async def register(
    db: AsyncSession,
    data: Register,
):
    email = data.email.strip().lower()
    if not email:
        raise HTTPException(status_code=400, detail="Email is required")
    try:
        validate_password(data.password)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    if await auth_repo.get_user_by_email(db, email):
        raise HTTPException(status_code=400, detail="Email already registered")

    user = Users(
        name=data.name.strip(), email=email,
        password=hash_password(data.password), is_active=True,
    )
    await auth_repo.save_user(db, user)
    await db.commit()
    await db.refresh(user)

    session = await create_login_session(db, user)
    return user, session


async def login(db: AsyncSession, data: Login):
    email = data.email.strip().lower()
    user  = await auth_repo.get_user_by_email(db, email)

    if not user:
        raise HTTPException(status_code=400, detail="Invalid credentials")
    if user.auth_provider == "google":
        raise HTTPException(status_code=400, detail="Please login with Google for this account")
    if not user.password:
        raise HTTPException(status_code=400, detail="Password login not available for this account")
    if not verify_password(data.password, user.password):
        raise HTTPException(status_code=400, detail="Invalid credentials")

    session = await create_login_session(db, user)
    return user, session


async def google_login(db: AsyncSession, code: str):
    async with httpx.AsyncClient() as client:
        token_res = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "redirect_uri": settings.GOOGLE_REDIRECT_URI,
                "grant_type": "authorization_code",
            },
        )
        token_res.raise_for_status()
        google_access = token_res.json().get("access_token")
        if not google_access:
            raise HTTPException(status_code=400, detail="Failed to fetch access token from Google")

        user_info_res = await client.get(
            "https://www.googleapis.com/oauth2/v3/userinfo",
            headers={"Authorization": f"Bearer {google_access}"},
        )
        user_info_res.raise_for_status()
        user_info = user_info_res.json()

    google_user = GoogleUserInfo(
        email=user_info.get("email"),
        name=user_info.get("name") or "",
        verified_email=user_info.get("email_verified", False),
    )
    if not google_user.verified_email:
        raise HTTPException(status_code=400, detail="Google email is not verified")

    email = google_user.email.strip().lower()
    user  = await auth_repo.get_user_by_email(db, email)
    if not user:
        user = Users(
            name=google_user.name.strip(), email=email,
            password=None, is_active=True, auth_provider="google",
        )
        await auth_repo.save_user(db, user)
        await db.commit()
        await db.refresh(user)

    session = await create_login_session(db, user)
    return user, session


async def change_password_using_access_token(db: AsyncSession, access_token: str, data: ChangePassword):
    user = await get_user_from_access_token(db, access_token)
    if user.auth_provider == "google":
        raise HTTPException(status_code=400, detail="Google account user can't change password!")
    if not verify_password(data.current_password, user.password):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    if data.new_password != data.confirm_new_password:
        raise HTTPException(status_code=400, detail="Passwords do not match")
    try:
        validate_password(data.new_password)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    user.password = hash_password(data.new_password)
    db.add(user)
    await auth_repo.delete_all_user_sessions(db, user.id)
    await db.commit()
    await db.refresh(user)
    return user


async def logout(db: AsyncSession, access_token: str | None = None):
    if not access_token:
        return None
    try:
        session = await auth_repo.get_session_by_access_token(db,access_token)
        if session:
            await auth_repo.delete_session_by_id(db,session.id)
            await db.commit()
    except Exception as e:
        print(f"Logout Error: {e}")