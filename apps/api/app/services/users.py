"""Stub-user identity (Stage 2).

Real authentication arrives in Stage 7 (ADR-0003). Until then every
request acts as the development stub user, get-or-created from
`DEV_STUB_USER_EMAIL`. Ownership checks always compare against this
user's id, so swapping in real auth later changes only this module.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.user import User


async def get_or_create_stub_user(db: AsyncSession) -> User:
    email = get_settings().dev_stub_user_email
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()
    if user is None:
        user = User(email=email, display_name="Dev User")
        db.add(user)
        await db.commit()
        await db.refresh(user)
    return user
