"""Stage 2 API tests: upload, validation, processing, ownership, delete.

Runs on a temporary SQLite database + temporary local storage with eager
(processing) execution — no Postgres/Redis/Docker required.
"""

import asyncio
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.db.base import Base
from app.db.session import get_db_session, get_sessionmaker_dep
from app.main import create_app
from app.models import ModelAsset, Project, User  # noqa: F401  (register tables)
from tests.gltf_fixtures import make_glb, make_gltf_embedded, make_gltf_missing_resource


@pytest.fixture()
async def stage2(tmp_path, monkeypatch):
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

    app = create_app()
    app.dependency_overrides[get_db_session] = override_session
    app.dependency_overrides[get_sessionmaker_dep] = lambda: maker

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client, maker
    await engine.dispose()


async def _create_project(client) -> str:
    response = await client.post("/api/v1/projects", json={"name": "Chair project"})
    assert response.status_code == 201
    return response.json()["id"]


async def _upload(client, project_id: str, filename: str, data: bytes, content_type: str):
    return await client.post(
        "/api/v1/models",
        data={"project_id": project_id},
        files={"file": (filename, data, content_type)},
    )


async def test_valid_glb_upload_processed_and_servable(stage2):
    client, _maker = stage2
    project_id = await _create_project(client)
    glb = make_glb()  # node translated +10 on X; local bounds [0,0,0]..[1,2,3]

    response = await _upload(client, project_id, "chair.glb", glb, "model/gltf-binary")
    assert response.status_code == 201
    body = response.json()
    assert body["format"] == "glb"
    assert body["status"] == "ready"  # eager processing in tests
    assert body["size_bytes"] == len(glb)
    assert body["mesh_count"] == 1
    assert body["material_count"] == 1
    assert body["node_count"] == 1
    assert body["dimensions"] == [1.0, 2.0, 3.0]
    assert body["bounding_box_min"] == [10.0, 0.0, 0.0]
    assert body["bounding_box_max"] == [11.0, 2.0, 3.0]

    listed = await client.get(f"/api/v1/projects/{project_id}/models")
    assert listed.status_code == 200
    assert [m["id"] for m in listed.json()] == [body["id"]]

    content = await client.get(f"/api/v1/models/{body['id']}/content")
    assert content.status_code == 200
    assert content.content == glb


async def test_valid_gltf_embedded_upload(stage2):
    client, _maker = stage2
    project_id = await _create_project(client)
    response = await _upload(
        client, project_id, "table.gltf", make_gltf_embedded(), "model/gltf+json"
    )
    assert response.status_code == 201
    assert response.json()["format"] == "gltf"
    assert response.json()["status"] == "ready"


async def test_scaled_node_dimensions(stage2):
    client, _maker = stage2
    project_id = await _create_project(client)
    response = await _upload(
        client, project_id, "scaled.glb", make_glb(scale=[2, 2, 2]), "model/gltf-binary"
    )
    assert response.status_code == 201
    assert response.json()["dimensions"] == [2.0, 4.0, 6.0]


async def test_rejects_wrong_extension(stage2):
    client, _maker = stage2
    project_id = await _create_project(client)
    response = await _upload(client, project_id, "notes.txt", b"hello", "text/plain")
    assert response.status_code == 422
    assert ".glb" in response.json()["detail"]


async def test_rejects_invalid_content_with_glb_extension(stage2):
    client, _maker = stage2
    project_id = await _create_project(client)
    response = await _upload(
        client, project_id, "fake.glb", b"not a glb at all", "model/gltf-binary"
    )
    assert response.status_code == 422
    assert "glTF" in response.json()["detail"]


async def test_rejects_gltf_with_missing_external_resource(stage2):
    client, _maker = stage2
    project_id = await _create_project(client)
    response = await _upload(
        client, project_id, "broken.gltf", make_gltf_missing_resource(), "model/gltf+json"
    )
    assert response.status_code == 422
    assert "missing.bin" in response.json()["detail"]


async def test_rejects_oversized_file(stage2, monkeypatch):
    client, _maker = stage2
    monkeypatch.setattr(get_settings(), "model_max_size_bytes", 10)
    project_id = await _create_project(client)
    response = await _upload(client, project_id, "big.glb", make_glb(), "model/gltf-binary")
    assert response.status_code == 413


async def test_unauthorized_access_returns_404(stage2):
    client, maker = stage2
    project_id = await _create_project(client)
    upload = await _upload(client, project_id, "chair.glb", make_glb(), "model/gltf-binary")
    model_id = upload.json()["id"]

    # Reassign the model (and a new project) to a different user in the DB.
    async with maker() as session:
        other = User(email="other@example.com")
        session.add(other)
        await session.flush()
        await session.execute(
            update(ModelAsset).where(ModelAsset.id == UUID(model_id)).values(user_id=other.id)
        )
        other_project = Project(user_id=other.id, name="Theirs")
        session.add(other_project)
        await session.commit()
        other_project_id = str(other_project.id)

    assert (await client.get(f"/api/v1/models/{model_id}")).status_code == 404
    assert (await client.get(f"/api/v1/models/{model_id}/content")).status_code == 404
    assert (await client.delete(f"/api/v1/models/{model_id}")).status_code == 404
    assert (await client.get(f"/api/v1/projects/{other_project_id}/models")).status_code == 404


async def test_celery_task_wrapper_runs_twice(stage2, tmp_path, monkeypatch):
    """Regression: a fresh engine per task run (event-loop reuse safety)."""
    from app.core.config import get_settings as _settings
    from app.models import ModelAsset
    from app.storage import get_storage
    from app.tasks import process_model
    from tests.gltf_fixtures import make_glb

    client, maker = stage2
    project_id = await _create_project(client)
    upload = await _upload(client, project_id, "twice.glb", make_glb(), "model/gltf-binary")
    model_id = upload.json()["id"]

    # Point the task wrapper (which builds its own engine from settings)
    # at the same test database the fixture created.
    url = f"sqlite+aiosqlite:///{tmp_path / 'test.db'}"
    monkeypatch.setattr(_settings(), "database_url", url)

    # Reset to processing, then run the real Celery task twice (two loops).
    for _ in range(2):
        async with maker() as session:
            asset = await session.get(ModelAsset, UUID(model_id))
            asset.status = "processing"
            asset.mesh_count = None
            await session.commit()
        # Each call runs in a fresh thread/event loop, like a real worker.
        result = await asyncio.to_thread(lambda: process_model.apply(args=[model_id]).get())
        assert result == "processed"
        async with maker() as session:
            asset = await session.get(ModelAsset, UUID(model_id))
            assert asset.status == "ready"
            assert asset.dimensions == [1.0, 2.0, 3.0]
    assert get_storage().exists(asset.storage_key)


async def test_scene_preparation_endpoint_persists_config(stage2):
    client, _maker = stage2
    project_id = await _create_project(client)
    upload = await _upload(client, project_id, "chair.glb", make_glb(), "model/gltf-binary")
    model_id = upload.json()["id"]

    payload = {"orientation": {"euler_deg": [0, 90, 0]}}  # yaw 90°: dims [1,2,3] → [3,2,1]
    prepared = await client.post(f"/api/v1/models/{model_id}/scene-preparation", json=payload)
    assert prepared.status_code == 200
    body = prepared.json()
    assert body["dimensions"] == [3.0, 2.0, 1.0]
    assert body["config"]["version"] == 1
    assert body["camera"]["type"] == "perspective"

    # GET /scene recomputes from the saved config.
    scene = await client.get(f"/api/v1/models/{model_id}/scene")
    assert scene.status_code == 200
    assert scene.json()["dimensions"] == [3.0, 2.0, 1.0]

    # And the saved config is visible on the model resource.
    model = await client.get(f"/api/v1/models/{model_id}")
    assert model.json()["scene_config"]["orientation"]["euler_deg"] == [0, 90, 0]


async def test_scene_endpoint_unauthorized_returns_404(stage2):
    from sqlalchemy import update as sa_update

    client, maker = stage2
    project_id = await _create_project(client)
    upload = await _upload(client, project_id, "chair.glb", make_glb(), "model/gltf-binary")
    model_id = upload.json()["id"]

    async with maker() as session:
        other = User(email="scene-other@example.com")
        session.add(other)
        await session.flush()
        await session.execute(
            sa_update(ModelAsset).where(ModelAsset.id == UUID(model_id)).values(user_id=other.id)
        )
        await session.commit()

    assert (await client.get(f"/api/v1/models/{model_id}/scene")).status_code == 404
    assert (
        await client.post(f"/api/v1/models/{model_id}/scene-preparation", json={})
    ).status_code == 404


async def test_delete_model_removes_row_and_file(stage2):
    client, _maker = stage2
    project_id = await _create_project(client)
    upload = await _upload(client, project_id, "chair.glb", make_glb(), "model/gltf-binary")
    model_id = upload.json()["id"]

    assert (await client.delete(f"/api/v1/models/{model_id}")).status_code == 204
    assert (await client.get(f"/api/v1/models/{model_id}")).status_code == 404
    assert (await client.get(f"/api/v1/models/{model_id}/content")).status_code == 404
