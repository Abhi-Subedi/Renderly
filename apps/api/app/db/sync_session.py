"""Synchronous SQLAlchemy sessionmaker for Celery tasks.

Render tasks run a blocking Blender subprocess in the worker thread, so
they use sync sessions (psycopg) instead of asyncio. The sync URL is
derived from the async DATABASE_URL (postgresql+asyncpg → postgresql+psycopg,
sqlite+aiosqlite → sqlite). A fresh engine is created per task run and
disposed afterwards — engines are bound to the event loop/thread that
created them in async contexts, and freshness avoids stale pools.
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings


def sync_database_url() -> str:
    url = get_settings().database_url
    url = url.replace("postgresql+asyncpg://", "postgresql+psycopg://")
    url = url.replace("sqlite+aiosqlite://", "sqlite://")
    return url


def make_sync_sessionmaker():
    engine = create_engine(sync_database_url(), pool_pre_ping=True)
    return engine, sessionmaker(bind=engine, expire_on_commit=False)
