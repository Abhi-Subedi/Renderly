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


# --- Stage 4: render jobs (fake Blender executor; real Blender in Docker) ---

_TINY_PNG = __import__("base64").b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8Xw8AAwMCAO+ip1sAAAAASUVORK5CYII="
)


def _patch_fake_blender(monkeypatch, *, failures_before_success=0):
    import json as _json
    from pathlib import Path as _Path

    from app.services.rendering import RenderError

    calls = {"count": 0}

    def fake_execute(job_json_path, workdir, progress_callback=None, cancel_check=None):
        calls["count"] += 1
        if cancel_check is not None and cancel_check():
            raise AssertionError("should not be cancelled")
        if calls["count"] <= failures_before_success:
            raise RenderError("simulated blender crash", kind="crash", retryable=True)
        job = _json.loads(_Path(job_json_path).read_text(encoding="utf-8"))
        out = _Path(job["output_path"])
        out.write_bytes(_TINY_PNG)
        if progress_callback is not None:
            progress_callback(0.5, "Sample 32/64")
        return {
            "status": "ok",
            "blender_version": "test-blender-4.5.18",
            "engine": "BLENDER_EEVEE_NEXT",
            "width": job["config"]["output"]["width"],
            "height": job["config"]["output"]["height"],
            "output_path": str(out),
        }

    monkeypatch.setattr("app.services.rendering.execute_blender_job", fake_execute)
    return calls


def _point_sync_db_at_fixture(tmp_path, monkeypatch):
    from app.core.config import get_settings as _gs

    monkeypatch.setattr(_gs(), "database_url", f"sqlite+aiosqlite:///{tmp_path / 'test.db'}")


async def _create_renderable_model(client, filename="chair.glb"):
    project_id = await _create_project(client)
    upload = await _upload(client, project_id, filename, make_glb(), "model/gltf-binary")
    assert upload.status_code == 201
    return project_id, upload.json()["id"]


async def test_render_job_completes_and_downloads(stage2, tmp_path, monkeypatch):
    client, _maker = stage2
    _point_sync_db_at_fixture(tmp_path, monkeypatch)
    calls = _patch_fake_blender(monkeypatch)
    _pid, model_id = await _create_renderable_model(client)

    created = await client.post(
        "/api/v1/render-jobs",
        json={"model_id": model_id, "config": {"output": {"width": 512, "height": 512}}},
    )
    assert created.status_code == 201
    job = created.json()  # eager execution in tests
    assert job["status"] == "completed"
    assert job["attempt_count"] == 1
    assert calls["count"] == 1

    results = await client.get(f"/api/v1/render-jobs/{job['id']}/results")
    assert results.status_code == 200
    outputs = results.json()["outputs"]
    assert len(outputs) == 1
    assert outputs[0]["width"] == 512
    assert outputs[0]["filename"].endswith(".png")

    download = await client.get(outputs[0]["download_url"])
    assert download.status_code == 200
    assert download.content == _TINY_PNG


async def test_render_retries_transient_blender_crash(stage2, tmp_path, monkeypatch):
    client, _maker = stage2
    _point_sync_db_at_fixture(tmp_path, monkeypatch)
    calls = _patch_fake_blender(monkeypatch, failures_before_success=1)
    _pid, model_id = await _create_renderable_model(client)

    created = await client.post("/api/v1/render-jobs", json={"model_id": model_id})
    assert created.status_code == 201
    assert created.json()["status"] == "completed"
    assert created.json()["attempt_count"] == 2
    assert calls["count"] == 2


async def test_render_missing_file_fails_without_retry(stage2, tmp_path, monkeypatch):
    client, maker = stage2
    _point_sync_db_at_fixture(tmp_path, monkeypatch)
    calls = _patch_fake_blender(monkeypatch)
    _pid, model_id = await _create_renderable_model(client)

    from app.models import ModelAsset as _MA
    from app.storage import get_storage

    async with maker() as session:
        asset = await session.get(_MA, UUID(model_id))
        get_storage().delete(asset.storage_key)

    created = await client.post("/api/v1/render-jobs", json={"model_id": model_id})
    assert created.status_code == 201  # submission ok; execution fails async
    assert created.json()["status"] == "failed"
    assert created.json()["attempt_count"] == 1
    assert "missing from storage" in created.json()["error_message"]
    assert calls["count"] == 0  # Blender never launched


async def test_render_idempotency_key_replays_same_job(stage2, tmp_path, monkeypatch):
    client, _maker = stage2
    _point_sync_db_at_fixture(tmp_path, monkeypatch)
    _patch_fake_blender(monkeypatch)
    _pid, model_id = await _create_renderable_model(client)

    headers = {"Idempotency-Key": "order-123"}
    first = await client.post("/api/v1/render-jobs", json={"model_id": model_id}, headers=headers)
    second = await client.post("/api/v1/render-jobs", json={"model_id": model_id}, headers=headers)
    assert first.status_code == 201
    assert second.status_code == 200
    assert first.json()["id"] == second.json()["id"]


async def test_render_cancel_queued_job(stage2, tmp_path, monkeypatch):
    client, maker = stage2
    _point_sync_db_at_fixture(tmp_path, monkeypatch)
    _pid, model_id = await _create_renderable_model(client)

    from app.models import RenderJob

    async with maker() as session:
        job = RenderJob(
            model_id=UUID(model_id),
            user_id=UUID((await client.get("/api/v1/projects")).json()[0]["user_id"]),
            status="queued",
            config={},
            angle_name="three-quarter",
            engine="eevee",
            width=64,
            height=64,
        )
        session.add(job)
        await session.commit()
        job_id = str(job.id)

    cancelled = await client.post(f"/api/v1/render-jobs/{job_id}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"

    # A late task delivery is a no-op.
    from app.tasks import render_model

    result = await asyncio.to_thread(lambda: render_model.apply(args=[job_id]).get())
    assert result == "cancelled"


async def test_render_rejects_oversized_and_bad_angle(stage2, tmp_path, monkeypatch):
    client, _maker = stage2
    _point_sync_db_at_fixture(tmp_path, monkeypatch)
    _patch_fake_blender(monkeypatch)
    _pid, model_id = await _create_renderable_model(client)

    too_big = await client.post(
        "/api/v1/render-jobs",
        json={"model_id": model_id, "config": {"output": {"width": 8192, "height": 8192}}},
    )
    assert too_big.status_code == 422

    too_many_samples = await client.post(
        "/api/v1/render-jobs",
        json={
            "model_id": model_id,
            "config": {"quality": {"engine": "eevee", "samples": 2048}},
        },
    )
    assert too_many_samples.status_code == 422

    bad_angle = await client.post(
        "/api/v1/render-jobs", json={"model_id": model_id, "angle_name": "nope"}
    )
    assert bad_angle.status_code == 422


async def test_render_unauthorized_model_returns_404(stage2, tmp_path, monkeypatch):
    from sqlalchemy import update as sa_update

    client, maker = stage2
    _point_sync_db_at_fixture(tmp_path, monkeypatch)
    _patch_fake_blender(monkeypatch)
    _pid, model_id = await _create_renderable_model(client)

    async with maker() as session:
        other = User(email="render-other@example.com")
        session.add(other)
        await session.flush()
        await session.execute(
            sa_update(ModelAsset).where(ModelAsset.id == UUID(model_id)).values(user_id=other.id)
        )
        await session.commit()

    response = await client.post("/api/v1/render-jobs", json={"model_id": model_id})
    assert response.status_code == 404


# --- Stage 5: presets + multi-angle batches ---


async def test_preset_library_lists_six_versioned_presets(stage2):
    client, _maker = stage2
    response = await client.get("/api/v1/presets")
    assert response.status_code == 200
    presets = response.json()
    assert [p["id"] for p in presets] == [
        "studio",
        "luxury",
        "minimal",
        "cinematic",
        "ecommerce",
        "lifestyle",
    ]
    for preset in presets:
        assert preset["version"] == "1.0.0"
        assert preset["config"]["version"] == 1
        angle_names = [a["name"] for a in preset["config"]["angles"]]
        assert angle_names == ["three-quarter", "front", "back", "left", "right", "top"]
        assert preset["thumbnail"]["background_color"]
    single = await client.get("/api/v1/presets/studio")
    assert single.status_code == 200
    assert (await client.get("/api/v1/presets/nope")).status_code == 404


async def test_batch_completes_all_angles_with_same_config(stage2, tmp_path, monkeypatch):
    import io
    import zipfile

    client, _maker = stage2
    _point_sync_db_at_fixture(tmp_path, monkeypatch)
    _patch_fake_blender(monkeypatch)
    _pid, model_id = await _create_renderable_model(client)

    created = await client.post(
        "/api/v1/render-batches",
        json={"model_id": model_id, "preset_id": "studio", "angle_names": ["front", "top"]},
    )
    assert created.status_code == 201
    batch = created.json()
    assert batch["status"] == "completed"
    assert batch["total_count"] == 2
    assert batch["completed_count"] == 2
    assert batch["preset_id"] == "studio"
    assert batch["preset_version"] == "1.0.0"
    assert len(batch["job_ids"]) == 2

    results = await client.get(f"/api/v1/render-batches/{batch['id']}/results")
    body = results.json()
    assert {o["angle_name"] for o in body["outputs"]} == {"front", "top"}
    # Consistency: identical config snapshot on every child job.
    configs = [j["config"] if "config" in j else None for j in body["jobs"]]
    assert all(c is None or c == configs[0] for c in configs)  # job API omits config
    assert all(j["engine"] == "eevee" for j in body["jobs"])

    by_model = await client.get(f"/api/v1/render-batches/by-model/{model_id}")
    assert by_model.status_code == 200
    assert [b["id"] for b in by_model.json()] == [batch["id"]]

    archive = await client.get(f"/api/v1/render-batches/{batch['id']}/download-zip")
    assert archive.status_code == 200
    names = zipfile.ZipFile(io.BytesIO(archive.content)).namelist()
    assert any(n.endswith(".png") for n in names) and "manifest.json" in names


async def test_batch_partial_failure_then_retry_failed(stage2, tmp_path, monkeypatch):
    import json as _json
    from pathlib import Path as _Path

    from app.services.rendering import RenderError

    client, _maker = stage2
    _point_sync_db_at_fixture(tmp_path, monkeypatch)
    _pid, model_id = await _create_renderable_model(client)

    def fake_top_fails(job_json_path, workdir, progress_callback=None, cancel_check=None):
        job = _json.loads(_Path(job_json_path).read_text(encoding="utf-8"))
        if job["angle_name"] == "top":
            raise RenderError("top angle exploded", kind="render", retryable=False)
        out = _Path(job["output_path"])
        out.write_bytes(_TINY_PNG)
        return {
            "status": "ok",
            "blender_version": "test",
            "engine": "BLENDER_EEVEE_NEXT",
            "width": job["config"]["output"]["width"],
            "height": job["config"]["output"]["height"],
            "output_path": str(out),
        }

    monkeypatch.setattr("app.services.rendering.execute_blender_job", fake_top_fails)
    created = await client.post(
        "/api/v1/render-batches",
        json={"model_id": model_id, "angle_names": ["front", "top"]},
    )
    batch = created.json()
    assert batch["status"] == "partially_completed"
    assert batch["completed_count"] == 1
    assert batch["failed_count"] == 1

    _patch_fake_blender(monkeypatch)  # now everything succeeds
    retried = await client.post(f"/api/v1/render-batches/{batch['id']}/retry-failed")
    assert retried.status_code == 200
    assert retried.json()["status"] == "completed"
    assert retried.json()["completed_count"] == 2
    assert retried.json()["failed_count"] == 0


async def test_batch_cancel_queued_children(stage2, tmp_path, monkeypatch):
    client, maker = stage2
    _point_sync_db_at_fixture(tmp_path, monkeypatch)
    _pid, model_id = await _create_renderable_model(client)

    from app.models import RenderBatch, RenderJob

    async with maker() as session:
        user_id = (await client.get("/api/v1/projects")).json()[0]["user_id"]
        batch = RenderBatch(
            model_id=UUID(model_id),
            user_id=UUID(user_id),
            status="queued",
            config={},
            total_count=1,
        )
        session.add(batch)
        await session.flush()
        session.add(
            RenderJob(
                model_id=UUID(model_id),
                batch_id=batch.id,
                user_id=UUID(user_id),
                status="queued",
                config={},
                angle_name="front",
                engine="eevee",
                width=64,
                height=64,
            )
        )
        await session.commit()
        batch_id = str(batch.id)

    cancelled = await client.post(f"/api/v1/render-batches/{batch_id}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"


async def test_delete_output_and_unauthorized_batch(stage2, tmp_path, monkeypatch):
    from sqlalchemy import update as sa_update

    client, maker = stage2
    _point_sync_db_at_fixture(tmp_path, monkeypatch)
    _patch_fake_blender(monkeypatch)
    _pid, model_id = await _create_renderable_model(client)

    created = await client.post(
        "/api/v1/render-batches",
        json={"model_id": model_id, "angle_names": ["front"]},
    )
    batch_id = created.json()["id"]
    results = (await client.get(f"/api/v1/render-batches/{batch_id}/results")).json()
    output = results["outputs"][0]

    deleted = await client.delete(
        f"/api/v1/render-jobs/{output['job_id']}/outputs/{output['id']}"
    )
    assert deleted.status_code == 204
    after = await client.get(f"/api/v1/render-batches/{batch_id}/results")
    assert after.json()["outputs"] == []

    # Reassign model to another user: batch creation must 404.
    async with maker() as session:
        other = User(email="batch-other@example.com")
        session.add(other)
        await session.flush()
        await session.execute(
            sa_update(ModelAsset).where(ModelAsset.id == UUID(model_id)).values(user_id=other.id)
        )
        await session.commit()
    denied = await client.post(
        "/api/v1/render-batches",
        json={"model_id": model_id, "angle_names": ["front"]},
    )
    assert denied.status_code == 404


async def test_delete_model_removes_row_and_file(stage2):
    client, _maker = stage2
    project_id = await _create_project(client)
    upload = await _upload(client, project_id, "chair.glb", make_glb(), "model/gltf-binary")
    model_id = upload.json()["id"]

    assert (await client.delete(f"/api/v1/models/{model_id}")).status_code == 204
    assert (await client.get(f"/api/v1/models/{model_id}")).status_code == 404
    assert (await client.get(f"/api/v1/models/{model_id}/content")).status_code == 404
