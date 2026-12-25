"""Stage 4 unit tests for the Blender subprocess runner (no Blender needed)."""

import base64

from app.services.rendering import (
    RenderError,
    _parse_progress,
    build_blender_command,
    execute_blender_job,
    scrubbed_env,
)

TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8Xw8AAwMCAO+ip1sAAAAASUVORK5CYII="
)


def test_build_blender_command_is_headless_json_contract():
    cmd = build_blender_command("blender", "/app/workers/blender/render.py", "/tmp/job.json")
    assert cmd[0] == "blender"
    assert "--background" in cmd
    assert "--factory-startup" in cmd
    assert cmd[cmd.index("--") + 1 :] == ["--input", "/tmp/job.json"]


def test_scrubbed_env_never_contains_secrets(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://user:secret@db/x")
    monkeypatch.setenv("S3_SECRET_ACCESS_KEY", "supersecret")
    env = scrubbed_env("/tmp/work")
    assert "DATABASE_URL" not in env
    assert "S3_SECRET_ACCESS_KEY" not in env
    assert set(env) <= {"PATH", "HOME", "TMPDIR", "LIBGL_ALWAYS_SOFTWARE", "PYTHONNOUSERSITE"}
    assert env["HOME"] == "/tmp/work"


def test_parse_progress_from_blender_output():
    assert _parse_progress("Sample 32/64") == 0.5
    assert _parse_progress("Fra:1 Mem:100M | 42.5%") == 0.425
    assert _parse_progress("Rendered 1 frames") is None


def test_execute_missing_binary_raises_structured_error(tmp_path, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "blender_binary", "/nonexistent/blender-xyz")
    job_json = tmp_path / "job.json"
    job_json.write_text("{}", encoding="utf-8")
    try:
        execute_blender_job(str(job_json), str(tmp_path))
        raise AssertionError("expected RenderError")
    except RenderError as exc:
        assert exc.kind == "config"
        assert exc.retryable is False
