"""Auth endpoints (Stage 7): register/login/logout/me + password reset.

Sessions are server-side rows referenced by an httpOnly cookie holding a
random token (only its hash is stored). Password reset tokens are
single-use, expire in 1h, and are delivered by the backend email
provider — the raw token never appears in API responses.
"""

import asyncio
import logging
import re
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.db.session import get_db_session
from app.models.user import User
from app.schemas.auth import (
    ForgotPasswordRequest,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    ResetPasswordRequest,
    UserResponse,
)
from app.services.auth import (
    LOCK_MINUTES,
    MAX_FAILED_LOGINS,
    consume_password_reset,
    create_password_reset,
    create_session,
    destroy_all_sessions,
    destroy_session,
    get_email_provider,
    hash_password,
    validate_password_strength,
    verify_password,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["auth"])

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _normalize_email(value: str) -> str:
    email = value.strip().lower()
    if not _EMAIL_RE.match(email):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Please enter a valid email address.",
        )
    return email


def _check_password_strength(password: str) -> None:
    problems = validate_password_strength(password)
    if problems:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Password " + "; ".join(problems) + ".",
        )


def _set_session_cookie(response: Response, raw_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_token,
        max_age=settings.session_ttl_days * 24 * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


async def _user_by_email(db: AsyncSession, email: str) -> User | None:
    result = await db.execute(select(User).where(User.email == email))
    return result.scalar_one_or_none()


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest, db: AsyncSession = Depends(get_db_session)
) -> Response:
    email = _normalize_email(payload.email)
    _check_password_strength(payload.password)
    if await _user_by_email(db, email) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )
    user = User(
        email=email,
        display_name=payload.display_name,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    raw = await create_session(db, user)
    response = JSONResponse(
        content=UserResponse.model_validate(user).model_dump(mode="json"),
        status_code=status.HTTP_201_CREATED,
    )
    _set_session_cookie(response, raw)
    return response


@router.post("/login", response_model=UserResponse)
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db_session)) -> Response:
    email = _normalize_email(payload.email)
    user = await _user_by_email(db, email)
    now = datetime.now(UTC)
    if user is not None and user.locked_until is not None:
        locked_until = user.locked_until
        if locked_until.tzinfo is None:
            locked_until = locked_until.replace(tzinfo=UTC)
        if locked_until > now:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many failed login attempts. Try again later.",
            )
    if not verify_password(payload.password, user.password_hash if user else None):
        if user is not None:
            user.failed_login_count = (user.failed_login_count or 0) + 1
            if user.failed_login_count >= MAX_FAILED_LOGINS:
                from datetime import timedelta

                user.locked_until = now + timedelta(minutes=LOCK_MINUTES)
                user.failed_login_count = 0
            await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password."
        )
    assert user is not None
    user.failed_login_count = 0
    user.locked_until = None
    await db.commit()
    raw = await create_session(db, user)
    response = JSONResponse(content=UserResponse.model_validate(user).model_dump(mode="json"))
    _set_session_cookie(response, raw)
    return response


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(request: Request, db: AsyncSession = Depends(get_db_session)) -> Response:
    settings = get_settings()
    token = request.cookies.get(settings.session_cookie_name)
    if token:
        await destroy_session(db, token)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(key=settings.session_cookie_name, path="/")
    return response


@router.get("/me", response_model=UserResponse)
async def me(user: User = Depends(get_current_user)) -> User:
    return user


@router.post("/forgot-password", response_model=MessageResponse)
async def forgot_password(
    payload: ForgotPasswordRequest, db: AsyncSession = Depends(get_db_session)
) -> MessageResponse:
    # Always the same response (no account enumeration).
    message = MessageResponse(
        message="If an account exists for that email, a password reset link has been sent."
    )
    try:
        email = _normalize_email(payload.email)
    except HTTPException:
        return message
    user = await _user_by_email(db, email)
    if user is None or not user.is_active:
        return message
    raw = await create_password_reset(db, user)
    settings = get_settings()
    url = f"{settings.frontend_base_url.rstrip('/')}/reset-password?token={raw}"
    try:
        await asyncio.to_thread(get_email_provider().send_password_reset, user.email, url)
    except Exception:  # noqa: BLE001 — mail failure must not leak/enumerate
        logger.exception("Failed to send password reset email for %s", user.email)
    return message


@router.post("/reset-password", response_model=MessageResponse)
async def reset_password(
    payload: ResetPasswordRequest, db: AsyncSession = Depends(get_db_session)
) -> MessageResponse:
    _check_password_strength(payload.password)
    user = await consume_password_reset(db, payload.token)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This reset link is invalid or has expired.",
        )
    user.password_hash = hash_password(payload.password)
    user.failed_login_count = 0
    user.locked_until = None
    await db.commit()
    await destroy_all_sessions(db, user.id)
    return MessageResponse(message="Password updated. Please log in with your new password.")
