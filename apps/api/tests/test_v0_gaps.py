"""v0 gap tests: camera intelligence, background library/uploads, custom presets."""

import base64
import json
from pathlib import Path

from app.services.camera_intelligence import recommend_cameras
from tests.test_model_upload import (
    _create_project,
    _patch_fake_blender,
    _point_sync_db_at_fixture,
    _upload,
    make_glb,
)

TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8Xw8AAwMCAO+ip1sAAAAASUVORK5CYII="
)


def test_camera_intelligence_tall_flat_long():
    tall = recommend_cameras([0, 0, 0], [1, 5, 1])
    assert tall["shape_class"] == "tall"
    scores = {r["name"]: r["score"] for r in tall["recommendations"]}
    assert scores["top"] < scores["front"]
    assert tall["hero_angle"] in ("front", "three-quarter")

    flat = recommend_cameras([0, 0, 0], [5, 0.5, 5])
    assert flat["shape_class"] == "flat"
    assert flat["recommendations"][0]["name"] == "top"

    long_obj = recommend_cameras([0, 0, 0], [8, 1, 1])
    assert long_obj["shape_class"] == "long"
    scores = {r["name"]: r["score"] for r in long_obj["recommendations"]}
    assert scores["left"] > scores["front"]

    balanced = recommend_cameras([0, 0, 0], [2, 2, 2])
    assert balanced["shape_class"] == "balanced"
    assert balanced["recommendations"][0]["reason"]


async def test_background_library_and_materialize(stage2):
    client, _maker = stage2
    library = await client.get("/api/v1/backgrounds/library")
    assert library.status_code == 200
    entries = library.json()
    kinds = {e["kind"] for e in entries}
    assert kinds == {"backdrop", "hdri"}
    assert {e["category"] for e in entries} >= {"Minimal", "Luxury", "Nature", "HDRI"}

    content = await client.get("/api/v1/backgrounds/library/dark-studio/content")
    assert content.status_code == 200
    assert content.content[:8] == b"\x89PNG\r\n\x1a\n"

    created = await client.post("/api/v1/backgrounds/library/dark-studio/materialize")
    assert created.status_code == 201
    assert created.json()["provider"] == "library"
    assert created.json()["status"] == "completed"
    assert created.json()["kind"] == "backdrop"


async def test_upload_own_background_and_delete(stage2):
    client, _maker = stage2
    created = await client.post(
        "/api/v1/backgrounds/upload",
        files={"file": ("mine.png", TINY_PNG, "image/png")},
        data={"kind": "backdrop"},
    )
    assert created.status_code == 201
    bg = created.json()
    assert bg["provider"] == "upload"
    assert bg["width"] == 1 and bg["height"] == 1

    bad = await client.post(
        "/api/v1/backgrounds/upload",
        files={"file": ("notes.txt", b"not an image", "text/plain")},
    )
    assert bad.status_code == 422

    deleted = await client.delete(f"/api/v1/backgrounds/{bg['id']}")
    assert deleted.status_code == 204
    assert (await client.get(f"/api/v1/ai/backgrounds/{bg['id']}")).status_code == 404


async def test_custom_preset_crud(stage2):
    client, _maker = stage2
    created = await client.post(
        "/api/v1/presets/custom",
        json={"name": "My look", "config": {"background": {"color": "#123456"}}},
    )
    assert created.status_code == 201
    custom = created.json()
    assert custom["source"] == "custom"
    assert custom["config"]["background"]["color"] == "#123456"

    library = await client.get("/api/v1/presets")
    assert any(p["id"] == custom["id"] for p in library.json())

    deleted = await client.delete(f"/api/v1/presets/custom/{custom['id']}")
    assert deleted.status_code == 204
    library = await client.get("/api/v1/presets")
    assert all(p["id"] != custom["id"] for p in library.json())


async def test_recent_jobs_list_with_thumbnail(stage2, tmp_path, monkeypatch):
    client, _maker = stage2
    _point_sync_db_at_fixture(tmp_path, monkeypatch)
    _patch_fake_blender(monkeypatch)
    project_id = await _create_project(client)
    upload = await _upload(client, project_id, "recent.glb", make_glb(), "model/gltf-binary")
    model_id = upload.json()["id"]

    job = await client.post(
        "/api/v1/render-jobs",
        json={"model_id": model_id, "config": {"output": {"width": 256, "height": 256}}},
    )
    assert job.json()["status"] == "completed"

    recent = await client.get("/api/v1/render-jobs?limit=5")
    assert recent.status_code == 200
    jobs = recent.json()
    assert len(jobs) == 1
    assert jobs[0]["output_count"] == 1
    assert jobs[0]["thumbnail_url"].startswith("/api/v1/render-jobs/")
    assert jobs[0]["project_id"] == project_id


async def test_jpeg_and_hdri_reach_blender_payload(stage2, tmp_path, monkeypatch):
    client, _maker = stage2
    _point_sync_db_at_fixture(tmp_path, monkeypatch)
    project_id = await _create_project(client)
    upload = await _upload(client, project_id, "jpeg.glb", make_glb(), "model/gltf-binary")
    model_id = upload.json()["id"]

    hdri = (await client.post("/api/v1/backgrounds/library/studio-hdri/materialize")).json()
    assert hdri["kind"] == "hdri"

    captured: dict = {}

    def capturing(job_json_path, workdir, progress_callback=None, cancel_check=None):
        job = json.loads(Path(job_json_path).read_text(encoding="utf-8"))
        captured["payload"] = job
        captured["env_exists"] = (
            Path(job["environment_image_path"]).exists()
            if job.get("environment_image_path")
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

    monkeypatch.setattr("app.services.rendering.execute_blender_job", capturing)
    job = await client.post(
        "/api/v1/render-jobs",
        json={
            "model_id": model_id,
            "config": {
                "output": {"width": 256, "height": 256, "format": "jpeg"},
                "environment": {"hdri_id": hdri["id"]},
            },
        },
    )
    assert job.json()["status"] == "completed"
    assert captured["payload"]["output_path"].endswith(".jpg")
    assert captured["payload"]["environment_image_path"] is not None
    assert captured["env_exists"] is True
