from fastapi import APIRouter, HTTPException, Depends, Response
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.schemas.auth_schema import SignupRequest, LoginRequest, AuthResponse, UserOut
from app.services.auth_service import (
    signup_user,
    authenticate_user,
    create_access_token,
    build_google_login_url,
    exchange_google_code,
    google_login_user,
)
from app.api.deps import get_current_user
from app.models.models import Profile

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/signup", response_model=AuthResponse)
async def signup(request: SignupRequest, response: Response, db: AsyncSession = Depends(get_db)):
    try:
        profile = await signup_user(db, request.email, request.full_name, request.password)
    except ValueError as e:
        raise HTTPException(status_code=400, detail={"error": "signup_failed", "message": str(e)})

    token = create_access_token(str(profile.id), profile.email)
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        samesite="lax",
        secure=False,
        max_age=settings_jwt_max_age(),
    )
    return AuthResponse(
        access_token=token,
        user_id=str(profile.id),
        email=profile.email,
        full_name=profile.full_name,
    )


@router.post("/login", response_model=AuthResponse)
async def login(request: LoginRequest, response: Response, db: AsyncSession = Depends(get_db)):
    try:
        profile = await authenticate_user(db, request.email, request.password)
    except ValueError as e:
        raise HTTPException(status_code=401, detail={"error": "login_failed", "message": str(e)})

    token = create_access_token(str(profile.id), profile.email)
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        samesite="lax",
        secure=False,
        max_age=settings_jwt_max_age(),
    )
    return AuthResponse(
        access_token=token,
        user_id=str(profile.id),
        email=profile.email,
        full_name=profile.full_name,
    )


@router.post("/logout")
async def logout(response: Response):
    response.delete_cookie("access_token")
    return {"message": "Logged out"}


@router.get("/me", response_model=UserOut)
async def me(current_user: Profile = Depends(get_current_user)):
    return UserOut(user_id=str(current_user.id), email=current_user.email, full_name=current_user.full_name)


# ── Google OAuth ──────────────────────────────────────────────

@router.get("/google/login")
async def google_login():
    """Redirect user to Google's OAuth consent screen."""
    url = build_google_login_url()
    return RedirectResponse(url=url)


@router.get("/google/callback")
async def google_callback(code: str, response: Response, db: AsyncSession = Depends(get_db)):
    """Handle Google OAuth callback: exchange code, create/link user, set cookie, redirect."""
    try:
        google_profile = await exchange_google_code(code)
    except Exception:
        raise HTTPException(status_code=400, detail={"error": "oauth_failed", "message": "Failed to authenticate with Google"})

    profile = await google_login_user(db, google_profile)
    token = create_access_token(str(profile.id), profile.email)

    redirect = RedirectResponse(url="http://localhost:5173", status_code=302)
    redirect.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        samesite="lax",
        secure=False,
        max_age=settings_jwt_max_age(),
    )
    return redirect


def settings_jwt_max_age() -> int:
    from app.core.config import settings
    return settings.JWT_EXPIRE_MINUTES * 60
