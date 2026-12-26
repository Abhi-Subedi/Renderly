"""Stage 7 tests: authentication flows + project CRUD/history (real auth).

Uses a real app with session-cookie auth (no dependency override) against
a temporary SQLite database.
"""

import re

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.base import Base
from app.db.session import get_db_session
from app.main import create_app
from app.models import User  # noqa: F401
from tests.gltf_fixtures import make_glb

STRONG = "Str0ngPassword!"


@pytest.fixture()
async def auth_app(tmp_path, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "cookie_secure", False)
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'auth.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(bind=engine, expire_on_commit=False)

    async def override_session():
        async with maker() as session:
            yield session

    app = create_app()
    app.dependency_overrides[get_db_session] = override_session
    transport = ASGITransport(app=app)

    def make_client() -> AsyncClient:
        return AsyncClient(transport=transport, base_url="http://test")

    yield make_client, maker
    await engine.dispose()


async def _register(client: AsyncClient, email: str, password: str = STRONG):
    return await client.post("/api/v1/auth/register", json={"email": email, "password": password})


async def test_register_login_logout_me_flow(auth_app):
    make_client, _maker = auth_app
    async with make_client() as client:
        # Unauthenticated access is rejected.
        assert (await client.get("/api/v1/projects")).status_code == 401

        created = await _register(client, "ada@example.com")
        assert created.status_code == 201
        assert created.json()["email"] == "ada@example.com"
        assert "renderly_session" in client.cookies

        me = await client.get("/api/v1/auth/me")
        assert me.status_code == 200
        assert me.json()["email"] == "ada@example.com"

        assert (await client.post("/api/v1/auth/logout")).status_code == 204
        assert (await client.get("/api/v1/auth/me")).status_code == 401

        wrong = await client.post(
            "/api/v1/auth/login", json={"email": "ada@example.com", "password": "WrongPass1!"}
        )
        assert wrong.status_code == 401

        logged_in = await client.post(
            "/api/v1/auth/login", json={"email": "ada@example.com", "password": STRONG}
        )
        assert logged_in.status_code == 200
        assert (await client.get("/api/v1/auth/me")).status_code == 200


async def test_register_validation_and_duplicate(auth_app):
    make_client, _maker = auth_app
    async with make_client() as client:
        weak = await _register(client, "bob@example.com", password="short")
        assert weak.status_code == 422

        bad_email = await _register(client, "not-an-email")
        assert bad_email.status_code == 422

        assert (await _register(client, "bob@example.com")).status_code == 201

    async with make_client() as other:
        duplicate = await _register(other, "bob@example.com")
        assert duplicate.status_code == 409


async def test_password_reset_flow(auth_app, monkeypatch):
    make_client, _maker = auth_app
    sent: list[tuple[str, str]] = []

    class CaptureProvider:
        def send_password_reset(self, to_email: str, reset_url: str) -> None:
            sent.append((to_email, reset_url))

    monkeypatch.setattr("app.api.v1.auth.get_email_provider", lambda: CaptureProvider())

    async with make_client() as client:
        assert (await _register(client, "carol@example.com")).status_code == 201

    async with make_client() as client:
        # Unknown email gets the same generic response (no enumeration).
        unknown = await client.post(
            "/api/v1/auth/forgot-password", json={"email": "ghost@example.com"}
        )
        assert unknown.status_code == 200
        assert sent == []

        known = await client.post(
            "/api/v1/auth/forgot-password", json={"email": "carol@example.com"}
        )
        assert known.status_code == 200
        assert known.json()["message"] == unknown.json()["message"]
        assert len(sent) == 1

        token = re.search(r"token=([\w\-]+)", sent[0][1]).group(1)
        reset = await client.post(
            "/api/v1/auth/reset-password",
            json={"token": token, "password": "N3wPassword!"},
        )
        assert reset.status_code == 200

        # Token is single-use.
        reused = await client.post(
            "/api/v1/auth/reset-password",
            json={"token": token, "password": "An0therPassword!"},
        )
        assert reused.status_code == 400

        old_login = await client.post(
            "/api/v1/auth/login",
            json={"email": "carol@example.com", "password": STRONG},
        )
        assert old_login.status_code == 401
        new_login = await client.post(
            "/api/v1/auth/login",
            json={"email": "carol@example.com", "password": "N3wPassword!"},
        )
        assert new_login.status_code == 200


async def test_project_rename_history_and_delete(auth_app):
    make_client, maker = auth_app
    async with make_client() as client:
        await _register(client, "dana@example.com")
        project = (await client.post("/api/v1/projects", json={"name": "Original"})).json()
        project_id = project["id"]

        renamed = await client.patch(
            f"/api/v1/projects/{project_id}",
            json={"name": "Renamed", "description": "Spring campaign"},
        )
        assert renamed.status_code == 200
        assert renamed.json()["name"] == "Renamed"
        assert renamed.json()["model_count"] == 0

        upload = await client.post(
            "/api/v1/models",
            data={"project_id": project_id},
            files={"file": ("p.glb", make_glb(), "model/gltf-binary")},
        )
        assert upload.status_code == 201

        history = await client.get(f"/api/v1/projects/{project_id}/history")
        assert history.status_code == 200
        body = history.json()
        assert body["project"]["name"] == "Renamed"
        assert [m["original_filename"] for m in body["models"]] == ["p.glb"]

        listed = await client.get("/api/v1/projects")
        assert listed.json()[0]["model_count"] == 1

        deleted = await client.delete(f"/api/v1/projects/{project_id}")
        assert deleted.status_code == 204
        assert (await client.get(f"/api/v1/projects/{project_id}")).status_code == 404

    # Cascade removed the model row too.
    from sqlalchemy import func, select

    from app.models import ModelAsset

    async with maker() as session:
        count = await session.scalar(select(func.count()).select_from(ModelAsset))
        assert count == 0


async def test_other_user_cannot_access_project(auth_app):
    make_client, _maker = auth_app
    async with make_client() as owner:
        await _register(owner, "owner@example.com")
        project_id = (await owner.post("/api/v1/projects", json={"name": "Mine"})).json()["id"]

    async with make_client() as stranger:
        await _register(stranger, "stranger@example.com")
        assert (await stranger.get(f"/api/v1/projects/{project_id}")).status_code == 404
        assert (
            await stranger.patch(f"/api/v1/projects/{project_id}", json={"name": "Hacked"})
        ).status_code == 404
        assert (await stranger.delete(f"/api/v1/projects/{project_id}")).status_code == 404
        assert (await stranger.get(f"/api/v1/projects/{project_id}/history")).status_code == 404
        # Stranger's list does not include the owner's project.
        assert (await stranger.get("/api/v1/projects")).json() == []
