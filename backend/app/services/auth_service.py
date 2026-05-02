import uuid
import hashlib
import base64
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import bcrypt
import httpx
from jose import jwt, JWTError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.models import Profile


def _pre_hash(password: str) -> bytes:
    """SHA-256 pre-hash to safely handle passwords longer than 72 bytes.

    bcrypt only processes the first 72 bytes of input. Pre-hashing with SHA-256
    and base64-encoding produces a fixed 44-byte string, guaranteeing bcrypt
    always receives the full password entropy. This is the Dropbox pattern.
    """
    digest = hashlib.sha256(password.encode("utf-8")).digest()
    return base64.b64encode(digest)


def hash_password(password: str) -> str:
    """Hash a password using bcrypt with SHA-256 pre-hashing."""
    pw_bytes = _pre_hash(password)
    salt = bcrypt.gensalt(rounds=12)
    hashed = bcrypt.hashpw(pw_bytes, salt)
    return hashed.decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    """Verify a password against its bcrypt hash."""
    pw_bytes = _pre_hash(plain)
    hashed_bytes = hashed.encode("utf-8")
    return bcrypt.checkpw(pw_bytes, hashed_bytes)


def create_access_token(user_id: str, email: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    payload = {"sub": user_id, "email": email, "exp": expire}
    return jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")


def decode_access_token(token: str) -> dict | None:
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
        return payload
    except JWTError:
        return None


async def signup_user(db: AsyncSession, email: str, full_name: str, password: str) -> Profile:
    """Create a new user profile with hashed password."""
    existing = await db.execute(select(Profile).where(Profile.email == email))
    if existing.scalar_one_or_none():
        raise ValueError("User with this email already exists")

    profile = Profile(
        id=uuid.uuid4(),
        email=email,
        full_name=full_name,
        hashed_password=hash_password(password),
    )
    db.add(profile)
    await db.commit()
    await db.refresh(profile)
    return profile


async def authenticate_user(db: AsyncSession, email: str, password: str) -> Profile:
    """Verify email/password and return profile."""
    result = await db.execute(select(Profile).where(Profile.email == email))
    profile = result.scalar_one_or_none()
    if not profile or not profile.hashed_password:
        raise ValueError("Invalid email or password")
    if not verify_password(password, profile.hashed_password):
        raise ValueError("Invalid email or password")
    return profile


async def get_user_by_id(db: AsyncSession, user_id: str) -> Profile | None:
    """Fetch a user by UUID."""
    result = await db.execute(select(Profile).where(Profile.id == uuid.UUID(user_id)))
    return result.scalar_one_or_none()


# ── Google OAuth ──────────────────────────────────────────────

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"


def build_google_login_url() -> str:
    """Build the Google OAuth consent screen URL."""
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": "openid email profile",
        "access_type": "offline",
        "prompt": "consent",
    }
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"


async def exchange_google_code(code: str) -> dict:
    """Exchange authorization code for Google user profile."""
    async with httpx.AsyncClient() as client:
        token_resp = await client.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "redirect_uri": settings.GOOGLE_REDIRECT_URI,
                "grant_type": "authorization_code",
            },
        )
        token_resp.raise_for_status()
        tokens = token_resp.json()

        userinfo_resp = await client.get(
            GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )
        userinfo_resp.raise_for_status()
        return userinfo_resp.json()


async def google_login_user(db: AsyncSession, google_profile: dict) -> Profile:
    """Find or create a user from Google profile. Handles account linking."""
    email = google_profile["email"]
    google_id = google_profile["id"]
    full_name = google_profile.get("name", email.split("@")[0])

    result = await db.execute(select(Profile).where(Profile.email == email))
    profile = result.scalar_one_or_none()

    if profile:
        # Account linking: existing email/password user logs in with Google
        if not profile.google_id:
            profile.google_id = google_id
            await db.commit()
            await db.refresh(profile)
        return profile

    # New Google-only user (no password)
    profile = Profile(
        id=uuid.uuid4(),
        email=email,
        full_name=full_name,
        hashed_password=None,
        google_id=google_id,
    )
    db.add(profile)
    await db.commit()
    await db.refresh(profile)
    return profile
