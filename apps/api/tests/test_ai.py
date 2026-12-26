"""Stage 6 tests: AI scene assistant + AI backgrounds (fake provider)."""

import base64
import json
from pathlib import Path
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.db.base import Base
from app.db.session import get_db_session, get_sessionmaker_dep
from app.main import create_app
from app.models import AIBackground, ModelAsset, User  # noqa: F401
from app.schemas.scene import SceneConfig
from app.services.ai import normalize_proposal
from tests.gltf_fixtures import make_glb
from tests.test_model_upload import _patch_fake_blender, _point_sync_db_at_fixture

TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8Xw8AAwMCAO+ip1sAAAAASUVORK5CYII="
)


@pytest.fixture()
async def ai_client(tmp_path, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "storage_local_root", str(tmp_path / "storage"))
    monkeypatch.setattr(settings, "celery_task_always_eager", True)
    monkeypatch.setattr(settings, "model_max_size_bytes", 1024 * 1024)
    monkeypatch.setattr(settings, "ai_provider", "fake")
    # Sync Celery tasks (background generation) derive their engine from
    # settings.database_url — point it at the fixture SQLite file.
    monkeypatch.setattr(
        settings, "database_url", f"sqlite+aiosqlite:///{tmp_path / 'test.db'}"
    )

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


async def _model_id(client) -> str:
    project_id = (await client.post("/api/v1/projects", json={"name": "AI test"})).json()["id"]
    upload = await client.post(
        "/api/v1/models",
        data={"project_id": project_id},
        files={"file": ("ai.glb", make_glb(), "model/gltf-binary")},
    )
    assert upload.status_code == 201
    return upload.json()["id"]


async def test_scene_assistant_luxury_prompt(ai_client):
    client, _maker = ai_client
    response = await client.post(
        "/api/v1/ai/scene-assistant",
        json={
            "prompt": "Make this look like a premium luxury advertisement",
            "current_config": {},
        },
    )
    assert response.status_code == 200
    body = response.json()
    paths = {c["path"] for c in body["changes"]}
    assert "lighting.rim_intensity" in paths
    assert body["config"]["background"]["type"] == "gradient"
    assert body["config"]["lighting"]["rim_intensity"] >= 3.0
    # Result is a fully valid shared config (round-trips the schema).
    SceneConfig(**body["config"])


async def test_scene_assistant_ecommerce_prompt(ai_client):
    client, _maker = ai_client
    response = await client.post(
        "/api/v1/ai/scene-assistant",
        json={"prompt": "Clean white ecommerce shot for a marketplace", "current_config": {}},
    )
    assert response.status_code == 200
    assert response.json()["config"]["background"]["color"] == "#ffffff"


async def test_scene_assistant_disabled_provider_503(ai_client, monkeypatch):
    client, _maker = ai_client
    monkeypatch.setattr(get_settings(), "ai_provider", "disabled")
    response = await client.post(
        "/api/v1/ai/scene-assistant", json={"prompt": "luxury please", "current_config": {}}
    )
    assert response.status_code == 503


async def test_scene_assistant_invalid_provider_output_502(ai_client, monkeypatch):
    client, _maker = ai_client
    monkeypatch.setattr(get_settings(), "ai_provider", "openai")
    monkeypatch.setattr(get_settings(), "openai_api_key", "test-key")

    class FakeResponse:
        status_code = 200

        def json(self):
            return {"choices": [{"message": {"content": "not json at all"}}]}

    class FakeClient:
        def __init__(self, *a, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, *a, **kw):
            return FakeResponse()

    monkeypatch.setattr("app.services.ai.httpx.Client", FakeClient)
    response = await client.post(
        "/api/v1/ai/scene-assistant", json={"prompt": "luxury please", "current_config": {}}
    )
    assert response.status_code == 502


def test_normalize_clamps_and_drops_unsupported():
    current = SceneConfig()
    config, changes, warnings = normalize_proposal(
        current,
        {
            "quality": {"engine": "eevee", "samples": 99999},
            "lighting": {"rim_intensity": 99, "bogus_field": 1},
            "background": {"color": "red", "type": "solid"},
            "evil": {"code": "import os; os.system('x')"},
            "output": {"width": 8192, "height": 8192},
        },
    )
    assert config.quality.samples == 512  # clamped to render cap
    assert config.lighting.rim_intensity == 10.0  # clamped to schema max
    assert config.background.color != "red"  # invalid color dropped
    assert config.output.width * config.output.height <= 16_777_216
    assert any("Ignored unsupported" in w for w in warnings)
    assert any(c["path"] == "quality.samples" for c in changes)


async def test_background_lifecycle_fake_provider(ai_client):
    client, _maker = ai_client
    model_id = await _model_id(client)
    created = await client.post(
        "/api/v1/ai/backgrounds",
        json={"model_id": model_id, "prompt": "sunset over the ocean"},
    )
    assert created.status_code == 201
    bg = created.json()  # eager generation in tests
    assert bg["status"] == "completed"
    assert bg["width"] == 512 and bg["height"] == 512

    content = await client.get(f"/api/v1/ai/backgrounds/{bg['id']}/content")
    assert content.status_code == 200
    assert content.content[:8] == b"\x89PNG\r\n\x1a\n"


async def test_background_unauthorized_404(ai_client):
    client, maker = ai_client
    created = await client.post("/api/v1/ai/backgrounds", json={"prompt": "forest clearing"})
    bg_id = created.json()["id"]
    async with maker() as session:
        other = User(email="bg-other@example.com")
        session.add(other)
        await session.flush()
        await session.execute(
            update(AIBackground)
            .where(AIBackground.id == UUID(bg_id))
            .values(user_id=other.id)
        )
        await session.commit()
    assert (await client.get(f"/api/v1/ai/backgrounds/{bg_id}")).status_code == 404
    assert (await client.get(f"/api/v1/ai/backgrounds/{bg_id}/content")).status_code == 404


async def test_applied_background_reaches_blender_payload(ai_client, tmp_path, monkeypatch):
    client, _maker = ai_client
    _point_sync_db_at_fixture(tmp_path, monkeypatch)
    model_id = await _model_id(client)
    bg = (await client.post("/api/v1/ai/backgrounds", json={"prompt": "studio backdrop"})).json()

    captured: dict = {}

    def capturing_executor(job_json_path, workdir, progress_callback=None, cancel_check=None):
        job = json.loads(Path(job_json_path).read_text(encoding="utf-8"))
        captured["background_image_path"] = job.get("background_image_path")
        captured["exists"] = (
            Path(captured["background_image_path"]).exists()
            if captured["background_image_path"]
            else False
        )
        out = Path(job["output_path"])
        out.write_bytes(TINY_PNG)
        return {
            "status": "ok",
            "blender_version": "test",
            "engine": "BLENDER_EEVEE_NEXT",
            "width": job["config"]["output"]["width"],
            "height": job["config"]["output"]["height"],
            "output_path": str(out),
        }

    monkeypatch.setattr("app.services.rendering.execute_blender_job", capturing_executor)
    job = await client.post(
        "/api/v1/render-jobs",
        json={
            "model_id": model_id,
            "config": {
                "output": {"width": 256, "height": 256},
                "background": {"type": "image", "image_id": bg["id"]},
            },
        },
    )
    assert job.status_code == 201
    assert job.json()["status"] == "completed"
    assert captured["background_image_path"] is not None
    assert captured["exists"] is True


async def test_render_with_missing_background_image_fails(ai_client, tmp_path, monkeypatch):
    client, _maker = ai_client
    _point_sync_db_at_fixture(tmp_path, monkeypatch)
    _patch_fake_blender(monkeypatch)
    model_id = await _model_id(client)
    from uuid import uuid4

    job = await client.post(
        "/api/v1/render-jobs",
        json={
            "model_id": model_id,
            "config": {"background": {"type": "image", "image_id": str(uuid4())}},
        },
    )
    assert job.status_code == 201
    assert job.json()["status"] == "failed"
    assert "AI background" in job.json()["error_message"]
