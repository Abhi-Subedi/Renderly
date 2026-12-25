"""Async SQLAlchemy engine/session factories.

The engine is created lazily (and cached) so importing this module never
opens a connection — important for tests and for `alembic` which builds
its own engine.
"""

from functools import lru_cache

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings


@lru_cache
def get_engine() -> AsyncEngine:
    return create_async_engine(get_settings().database_url, pool_pre_ping=True)


@lru_cache
def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(bind=get_engine(), expire_on_commit=False)


def get_sessionmaker_dep() -> async_sessionmaker[AsyncSession]:
    """Dependency returning the sessionmaker itself (for background tasks)."""
    return get_sessionmaker()


async def get_db_session() -> AsyncSession:
    """FastAPI dependency: yields one async session per request."""
    async with get_sessionmaker()() as session:
        yield session
