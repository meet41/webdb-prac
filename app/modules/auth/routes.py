from fastapi import APIRouter, Depends, Request, Form
from typing import Annotated
from fastapi.responses import RedirectResponse, HTMLResponse
from fastapi.templating import Jinja2Templates
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select as sa_select
from app.config import settings
from app.dependencies import get_db, get_current_user
from app.modules.auth.schemas import Register, Login, ChangePassword
from app.modules.auth import service as auth_service
from app.modules.auth import repository as auth_repo
from app.modules.organizations import repository as org_repo

auth_router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


async def get_sidebar_context(db: AsyncSession, user_id: int):
    # Fetch org details and role for sidebar consistency
    org_name = None
    organization_id = None
    role = None
    has_pending_request = False

    from app.modules.organizations.repository import (
        check_existing_member,
        get_org_by_id,
    )

    membership = await check_existing_member(db, user_id)
    if membership:
        role = membership.role
        organization_id = membership.organization_id
        org = await get_org_by_id(db, organization_id)
        if org:
            org_name = org.organization_name
    else:
        # Check for pending request
        from sqlalchemy import select
        from app.modules.organizations.models import (
            OrganizationJoinRequests,
            Organizations,
        )

        pending_res = await db.execute(
            select(OrganizationJoinRequests, Organizations.organization_name)
            .join(
                Organizations,
                OrganizationJoinRequests.organization_id == Organizations.id,
            )
            .where(
                OrganizationJoinRequests.user_id == user_id,
                OrganizationJoinRequests.status == "PENDING",
            )
        )
        row = pending_res.first()
        if row:
            pending_req, org_name = row
            organization_id = pending_req.organization_id
            role = "PENDING"
            has_pending_request = True
        else:
            # Check if removed or org deleted
            
            removed_res = await db.execute(
                select(OrganizationJoinRequests)
                .where(
                    OrganizationJoinRequests.user_id == user_id,
                    OrganizationJoinRequests.status.in_(["REMOVED", "REJECTED", "ORG_DELETED"])
                )
            )
            match = removed_res.scalars().first()
            if match:
                role = match.status if match.status == "ORG_DELETED" else "NO_ORG"

    return {
        "org_name": org_name,
        "organization_id": organization_id,
        "role": role,
        "has_pending_request": has_pending_request,
    }


# OAuth2 Password Bearer
@auth_router.post("/auth/token")
async def token_endpoint(
    db: AsyncSession = Depends(get_db),
    form_data: OAuth2PasswordRequestForm = Depends(),
):
    user, session = await auth_service.login(
        db,
        Login(email=form_data.username, password=form_data.password),
    )
    return {
        "access_token": session.raw_access_token,
        "refresh_token": session.refresh_token,
        "token_type": "bearer",
    }


# Google OAuth
@auth_router.get("/auth/google")
async def google_login():
    url = (
        "https://accounts.google.com/o/oauth2/auth"
        f"?client_id={settings.GOOGLE_CLIENT_ID}"
        f"&redirect_uri={settings.GOOGLE_REDIRECT_URI}"
        "&response_type=code"
        "&scope=openid%20email%20profile"
        "&access_type=offline&prompt=select_account"
    )

    return RedirectResponse(url=url)


@auth_router.get("/auth/google/callback")
async def google_callback(
    request: Request,
    code: str,
    db: AsyncSession = Depends(get_db),
):
    try:
        user, session = await auth_service.google_login(db, code)

    except Exception as e:
        msg = str(getattr(e, "detail", e))
        return RedirectResponse(
            url=f"/auth/login?error={msg}",
            status_code=303,
        )

    redirect_url = await auth_service.get_redirect_for_user(db, user.id)

    res = RedirectResponse(url=redirect_url, status_code=303)
    
    res.set_cookie(
        key="access_token",
        value=session.raw_access_token,
        httponly=True,
        path="/",
        samesite="lax",
        max_age=settings.REFRESH_TOKEN_DAYS * 24 * 60 * 60,
    )

    return res


@auth_router.get("/auth/register", response_class=HTMLResponse)
async def register_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="register.html",
    )


@auth_router.post("/auth/register")
async def register_submit(request: Request,form_data: Annotated[Register, Form()],db: AsyncSession = Depends(get_db),
):
    try:
        user, session = await auth_service.register(
            db,
            form_data,
        )

        redirect_url = await auth_service.get_redirect_for_user(
            db,
            user.id,
        )

    except Exception as e:
        msg = str(getattr(e, "detail", str(e)))
        response = templates.TemplateResponse(
            request=request,
            name="register.html",
            context={"error": msg},
            status_code=400
        )
        # Clear any existing cookies
        response.delete_cookie("access_token", path="/")
        return response

    res = RedirectResponse(
        url=redirect_url,
        status_code=303,
    )

    res.set_cookie(
        key="access_token",
        value=session.raw_access_token,
        httponly=True,
        path="/",
        samesite="lax",
        max_age=settings.REFRESH_TOKEN_DAYS * 24 * 60 * 60,
    )

    return res


@auth_router.get("/auth/login", response_class=HTMLResponse)
async def login_page(
    request: Request,
    error: str = None,
    msg: str = None,
):
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={
            "error": error,
            "msg": msg,
        },
    )


@auth_router.post("/auth/login")
async def login_submit(request: Request,form_data: Annotated[Login, Form()],db: AsyncSession = Depends(get_db)):
    try:
        user, session = await auth_service.login(
            db,
            form_data,
        )

        redirect_url = await auth_service.get_redirect_for_user(
            db,
            user.id,
        )   

    except Exception as e:
        response = templates.TemplateResponse(
            request=request,
            name="login.html",
            context={"error": e},
            status_code=400
        )
        # Clear any existing cookies
        response.delete_cookie("access_token", path="/")
        return response

    res = RedirectResponse(
        url=redirect_url,
        status_code=303,
    )

    res.set_cookie(
        key="access_token",
        value=session.raw_access_token,
        httponly=True,
        path="/",
        samesite="lax",
        max_age=settings.REFRESH_TOKEN_DAYS * 24 * 60 * 60
    )

    return res


@auth_router.get("/", response_class=HTMLResponse)
async def home(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_current_user),
):
    redirect_url = await auth_service.get_redirect_for_user(db,user_id)
    if redirect_url != "/":
        return RedirectResponse(url=redirect_url,status_code=303)

    user = await auth_repo.get_user_by_id(db,user_id)
    return templates.TemplateResponse(request=request,name="home.html",context={"user": user})


@auth_router.get("/dashboard/created", response_class=HTMLResponse)
async def created_org_dashboard(request: Request, db: AsyncSession = Depends(get_db), user_id: int = Depends(get_current_user)):

    member = await org_repo.check_existing_member(db, user_id=user_id)

    if member:
        org = await org_repo.get_org_by_id(db,member.organization_id)
        return RedirectResponse(url=f"/api/organization/{org.id}/dashboard",status_code=303)

    user = await auth_repo.get_user_by_id(db, user_id)
    response = templates.TemplateResponse(
        request=request,
        name="create_organization.html",
        context={
            "user": user,
        },
    )


    return response


@auth_router.get("/dashboard/joined", response_class=HTMLResponse)
async def joined_org_dashboard(request: Request, db: AsyncSession = Depends(get_db), user_id: int = Depends(get_current_user)):
    join = await org_repo.check_existing_member(db, user_id=user_id)

    if join:
        org = await org_repo.get_org_by_id(db,join.organization_id)
        # Owner
        if join.role == "OWNER":
            return RedirectResponse(url=f"/api/organization/{org.id}/dashboard",status_code=303)
        # Member
        return RedirectResponse(url=f"/api/organization/{org.id}/dashboard",status_code=303)

    # Check for pending requests
    from app.modules.organizations.models import OrganizationJoinRequests
    from sqlalchemy import select
    
    pending_res = await db.execute(
        select(OrganizationJoinRequests.organization_id)
        .where(OrganizationJoinRequests.user_id == user_id, OrganizationJoinRequests.status == "PENDING")
    )
    pending_org_id = pending_res.scalars().first()
    if pending_org_id:
        return RedirectResponse(url=f"/api/organization/{pending_org_id}/dashboard", status_code=303)

    user = await auth_repo.get_user_by_id(db,user_id)

    response = templates.TemplateResponse(request=request,name="join_organization.html",context={"user": user,})
    new_access = getattr(request.state,"new_access_token",None)

    if new_access:
        response.set_cookie(
            key="access_token",
            value=new_access,
            httponly=True,
            path="/",
            samesite="lax",
        )

    return response


@auth_router.get("/profile", response_class=HTMLResponse)
async def profile_page(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_current_user),
):
    user = await auth_repo.get_user_by_id(
        db,
        user_id,
    )

    sidebar_ctx = await get_sidebar_context(db, user_id)

    response = templates.TemplateResponse(
        request=request,
        name="profile.html",
        context={
            "user": user,
            **sidebar_ctx
        },
    )

    return response


@auth_router.post("/profile/update-name")
async def update_name(
    request: Request,
    name: str = Form(...),
    db: AsyncSession = Depends(get_db),
    user_id: int = Depends(get_current_user),
):
    user = await auth_repo.get_user_by_id(db, user_id)
    user.name = name.strip()

    db.add(user)
    await db.commit()

    return RedirectResponse(
        "/profile?success=Name+updated+successfully",
        status_code=303,
    )


@auth_router.get("/change-password")
async def change_password_page(request: Request,error: str = None,db: AsyncSession = Depends(get_db),user_id=Depends(get_current_user)):
    if not user_id:
        return RedirectResponse("/auth/login", status_code=303)

    sidebar_ctx = await get_sidebar_context(db, user_id)

    return templates.TemplateResponse(
        request=request,
        name="change_password.html",
        context={
            "error": error,
            **sidebar_ctx
        },
    )


@auth_router.post("/change-password")
async def change_password_submit(request: Request,form_data: Annotated[ChangePassword, Form()],db: AsyncSession = Depends(get_db)):
    token = request.cookies.get("access_token")

    if not token:
        return RedirectResponse(
            url="/auth/login?error=Please login",
            status_code=303,
        )

    try:
        await auth_service.change_password_using_access_token(
            db,
            token,
            form_data,
        )

    except Exception as e:
        msg = str(getattr(e, "detail", e))

        return RedirectResponse(
            url=f"/change-password?error={msg}",
            status_code=303,
        )

    res = RedirectResponse(
        url="/auth/login?msg=Password updated successfully, please login again.",
        status_code=303,
    )

    res.delete_cookie("access_token", path="/")

    return res


@auth_router.post("/auth/logout")
async def logout_submit(request: Request, db: AsyncSession = Depends(get_db)):
    access_token = request.cookies.get("access_token")
    try:
        if access_token:
            await auth_service.logout(db, access_token=access_token)
    except Exception as e:
        return e
    res = RedirectResponse(url="/auth/login?msg=Logged out successfully", status_code=303)
    res.delete_cookie("access_token", path="/")

    return res
