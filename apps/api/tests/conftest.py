"""Shared test fixtures.

Tests run without Docker/Postgres/Redis: the `/ready` checks are
monkeypatched, and the app is exercised through httpx's ASGI transport.
"""

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import app.api.v1.health as health
from app.core.config import get_settings
from app.db.base import Base
from app.db.session import get_db_session, get_sessionmaker_dep
from app.main import create_app
from app.models import User  # noqa: F401  (register tables)


@pytest.fixture
async def client(monkeypatch):
    async def db_ok() -> bool:
        return True

    async def redis_ok() -> bool:
        return True

    monkeypatch.setattr(health, "check_database", db_ok)
    monkeypatch.setattr(health, "check_redis", redis_ok)

    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as test_client:
        yield test_client


@pytest.fixture()
async def stage2(tmp_path, monkeypatch):
    """App on a temp SQLite DB + temp storage, stub identity, eager tasks."""
    settings = get_settings()
    monkeypatch.setattr(settings, "storage_local_root", str(tmp_path / "storage"))
    monkeypatch.setattr(settings, "celery_task_always_eager", True)
    monkeypatch.setattr(settings, "model_max_size_bytes", 1024 * 1024)

    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'test.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(bind=engine, expire_on_commit=False)

    async def override_session():
        async with maker() as session:
            yield session

    async with maker() as session:
        stub_user = User(email="dev@renderly.local", display_name="Dev User")
        session.add(stub_user)
        await session.commit()

    from app.api.deps import get_current_user

    app = create_app()
    app.dependency_overrides[get_db_session] = override_session
    app.dependency_overrides[get_sessionmaker_dep] = lambda: maker
    app.dependency_overrides[get_current_user] = lambda: stub_user

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client, maker
    await engine.dispose()
