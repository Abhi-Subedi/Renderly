"""Authentication primitives (Stage 7): passwords, sessions, reset mail.

Passwords: Argon2id. Sessions/resets: random tokens, only SHA-256 hashes
stored. Email delivery is behind a provider abstraction (console for
local dev, SMTP when configured) so tests can capture reset links.
"""

import hashlib
import logging
import secrets
import smtplib
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from typing import Protocol

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.auth_tokens import PasswordResetToken, UserSession
from app.models.user import User

logger = logging.getLogger(__name__)

_hasher = PasswordHasher()
MAX_FAILED_LOGINS = 10
LOCK_MINUTES = 15
RESET_TTL_HOURS = 1

_dummy_hash: str | None = None


def _get_dummy_hash() -> str:
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = _hasher.hash("dummy-password-for-timing-equalization")
    return _dummy_hash


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    """Constant-ish verification; unknown users verify against a dummy hash."""
    target = password_hash if password_hash else _get_dummy_hash()
    try:
        return _hasher.verify(target, password) and bool(password_hash)
    except (VerificationError, InvalidHashError):
        return False


def validate_password_strength(password: str) -> list[str]:
    problems: list[str] = []
    if len(password) < 10:
        problems.append("must be at least 10 characters")
    if not any(c.isupper() for c in password):
        problems.append("must contain an uppercase letter")
    if not any(c.islower() for c in password):
        problems.append("must contain a lowercase letter")
    if not any(c.isdigit() for c in password):
        problems.append("must contain a number")
    return problems


def _hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


async def create_session(db: AsyncSession, user: User) -> str:
    raw = secrets.token_urlsafe(32)
    expires = datetime.now(UTC) + timedelta(days=get_settings().session_ttl_days)
    db.add(UserSession(user_id=user.id, token_hash=_hash_token(raw), expires_at=expires))
    await db.commit()
    return raw


async def get_user_by_session_token(db: AsyncSession, raw: str) -> User | None:
    result = await db.execute(select(UserSession).where(UserSession.token_hash == _hash_token(raw)))
    session = result.scalar_one_or_none()
    if session is None:
        return None
    expires = session.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=UTC)
    if expires <= datetime.now(UTC):
        await db.delete(session)
        await db.commit()
        return None
    user = await db.get(User, session.user_id)
    if user is None or not user.is_active:
        return None
    return user


async def destroy_session(db: AsyncSession, raw: str) -> None:
    result = await db.execute(select(UserSession).where(UserSession.token_hash == _hash_token(raw)))
    session = result.scalar_one_or_none()
    if session is not None:
        await db.delete(session)
        await db.commit()


async def destroy_all_sessions(db: AsyncSession, user_id) -> None:
    result = await db.execute(select(UserSession).where(UserSession.user_id == user_id))
    for session in result.scalars().all():
        await db.delete(session)
    await db.commit()


async def create_password_reset(db: AsyncSession, user: User) -> str:
    raw = secrets.token_urlsafe(32)
    expires = datetime.now(UTC) + timedelta(hours=RESET_TTL_HOURS)
    db.add(PasswordResetToken(user_id=user.id, token_hash=_hash_token(raw), expires_at=expires))
    await db.commit()
    return raw


async def consume_password_reset(db: AsyncSession, raw: str) -> User | None:
    result = await db.execute(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == _hash_token(raw))
    )
    token = result.scalar_one_or_none()
    if token is None or token.used_at is not None:
        return None
    expires = token.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=UTC)
    if expires <= datetime.now(UTC):
        return None
    token.used_at = datetime.now(UTC)
    await db.commit()
    return await db.get(User, token.user_id)


class EmailProvider(Protocol):
    def send_password_reset(self, to_email: str, reset_url: str) -> None: ...


class ConsoleEmailProvider:
    """Local-dev provider: logs the reset link (visible in API logs)."""

    def send_password_reset(self, to_email: str, reset_url: str) -> None:
        logger.info("Password reset link for %s: %s", to_email, reset_url)


class SMTPEmailProvider:
    def send_password_reset(self, to_email: str, reset_url: str) -> None:
        settings = get_settings()
        message = EmailMessage()
        message["Subject"] = "Reset your Renderly password"
        message["From"] = settings.smtp_from
        message["To"] = to_email
        message.set_content(
            f"Reset your Renderly password using this link (valid {RESET_TTL_HOURS} hour):\n\n"
            f"{reset_url}\n\nIf you did not request this, ignore this email."
        )
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30) as smtp:
            if settings.smtp_use_tls:
                smtp.starttls()
            if settings.smtp_username:
                smtp.login(settings.smtp_username, settings.smtp_password)
            smtp.send_message(message)


def get_email_provider() -> EmailProvider:
    settings = get_settings()
    if settings.email_provider.lower() == "smtp" and settings.smtp_host:
        return SMTPEmailProvider()
    return ConsoleEmailProvider()
