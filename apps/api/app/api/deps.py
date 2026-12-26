"""Shared API dependencies: authenticated current user (Stage 7).

Protected routes depend on `get_current_user`, which resolves the
httpOnly session cookie to a user. The legacy stub user is only used
when ALLOW_STUB_USER=true (explicit local-dev fallback; tests override
this dependency instead).
"""

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.session import get_db_session
from app.models.user import User
from app.services.auth import get_user_by_session_token
from app.services.users import get_or_create_stub_user


async def get_current_user(request: Request, db: AsyncSession = Depends(get_db_session)) -> User:
    settings = get_settings()
    token = request.cookies.get(settings.session_cookie_name)
    if token:
        user = await get_user_by_session_token(db, token)
        if user is not None:
            return user
    if settings.allow_stub_user:
        return await get_or_create_stub_user(db)
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated. Please log in.",
        headers={"WWW-Authenticate": "Cookie"},
    )
