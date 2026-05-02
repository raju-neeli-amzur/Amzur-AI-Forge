from fastapi import Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.services.auth_service import decode_access_token, get_user_by_id
from app.models.models import Profile


async def get_current_user(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> Profile:
    """Extract user from JWT in httpOnly cookie."""
    token = request.cookies.get("access_token")
    if not token:
        raise HTTPException(status_code=401, detail={"error": "unauthorized", "message": "Not authenticated"})

    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail={"error": "unauthorized", "message": "Invalid token"})

    user = await get_user_by_id(db, payload["sub"])
    if not user:
        raise HTTPException(status_code=401, detail={"error": "unauthorized", "message": "User not found"})

    return user
