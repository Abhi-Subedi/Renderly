"""Shared test fixtures.

Tests run without Docker/Postgres/Redis: the `/ready` checks are
monkeypatched, and the app is exercised through httpx's ASGI transport.
"""

import pytest
from httpx import ASGITransport, AsyncClient

import app.api.v1.health as health
from app.main import create_app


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
