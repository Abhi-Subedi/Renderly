"""Blender subprocess execution (Stage 4).

The Celery worker (regular Python) launches Blender headless as an
isolated subprocess — Blender never imports application code (ADR-0002).
Contracts are JSON files in a per-job work directory:

  in:  job.json      {config, prepared, model_path, output_path, angle_name}
  out: manifest.json {status, blender_version, engine, width, height, error}

Security: the subprocess gets a scrubbed environment (allow-list only —
no DATABASE_URL, no S3 keys, no app secrets), runs with cwd inside the
work directory, and is hard-killed on timeout/cancel. Progress is parsed
from Blender's own stdout (Cycles "Sample k/N" or percent lines); nothing
is invented.
"""

import json
import os
import re
import selectors
import signal
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

from app.core.config import get_settings

_SAMPLE_RE = re.compile(r"Sample\s+(\d+)/(\d+)")
_PERCENT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*%")
_RETRYABLE_HINTS = ("out of memory", "cannot allocate", "killed", "segfault", "crash", "abort")


class RenderError(Exception):
    def __init__(self, message: str, *, kind: str = "render", retryable: bool = False):
        super().__init__(message)
        self.kind = kind
        self.retryable = retryable


class RenderCancelled(Exception):
    pass


def build_blender_command(binary: str, script_path: str, job_json_path: str) -> list[str]:
    return [
        binary,
        "--background",
        "--factory-startup",
        "--python",
        script_path,
        "--",
        "--input",
        job_json_path,
    ]


def scrubbed_env(workdir: str) -> dict[str, str]:
    """Allow-list environment for the Blender subprocess (no app secrets)."""
    return {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": workdir,
        "TMPDIR": workdir,
        "LIBGL_ALWAYS_SOFTWARE": "1",
        "PYTHONNOUSERSITE": "1",
    }


def _terminate(proc: subprocess.Popen) -> None:
    try:
        if os.name == "posix":
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        else:
            proc.terminate()
        proc.wait(timeout=5)
    except Exception:  # noqa: BLE001
        try:
            proc.kill()
        except Exception:  # noqa: BLE001
            pass


def _parse_progress(line: str) -> float | None:
    m = _SAMPLE_RE.search(line)
    if m and int(m.group(2)) > 0:
        return min(int(m.group(1)) / int(m.group(2)), 1.0)
    m = _PERCENT_RE.search(line)
    if m:
        value = float(m.group(1))
        if 0 <= value <= 100:
            return value / 100.0
    return None


def execute_blender_job(
    job_json_path: str,
    workdir: str,
    *,
    progress_callback: Callable[[float, str], None] | None = None,
    cancel_check: Callable[[], bool] | None = None,
) -> dict:
    """Run Blender for one job; return the manifest dict on success."""
    settings = get_settings()
    manifest_path = Path(workdir) / "manifest.json"
    command = build_blender_command(
        settings.blender_binary, settings.blender_script_path, job_json_path
    )

    try:
        proc = subprocess.Popen(
            command,
            cwd=workdir,
            env=scrubbed_env(workdir),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            start_new_session=(os.name == "posix"),
        )
    except FileNotFoundError as exc:
        raise RenderError(
            f"Blender binary not found: {settings.blender_binary}", kind="config", retryable=False
        ) from exc

    assert proc.stdout is not None
    selector = selectors.DefaultSelector()
    selector.register(proc.stdout, selectors.EVENT_READ)
    deadline = time.monotonic() + settings.render_timeout_seconds
    buffer = ""
    tail: list[str] = []
    last_progress_sent = -1.0

    try:
        while True:
            if cancel_check is not None and cancel_check():
                _terminate(proc)
                raise RenderCancelled()
            if time.monotonic() > deadline:
                _terminate(proc)
                raise RenderError(
                    f"Render timed out after {settings.render_timeout_seconds}s",
                    kind="timeout",
                    retryable=False,
                )
            events = selector.select(timeout=1.0)
            if not events:
                if proc.poll() is not None:
                    break
                continue
            chunk = os.read(proc.stdout.fileno(), 4096).decode("utf-8", errors="ignore")
            if not chunk:
                break
            buffer += chunk
            while "\n" in buffer:
                line, buffer = buffer.split("\n", 1)
                tail.append(line)
                if len(tail) > 40:
                    tail.pop(0)
                fraction = _parse_progress(line)
                if (
                    fraction is not None
                    and progress_callback is not None
                    and abs(fraction - last_progress_sent) >= 0.02
                ):
                    last_progress_sent = fraction
                    progress_callback(fraction, line.strip()[:200])
            if proc.poll() is not None:
                # drain any remaining output on next loop iterations
                continue
    finally:
        selector.close()
        if proc.poll() is None and (cancel_check is None or not cancel_check()):
            # Normal/error exits already terminated or finished; safety net.
            pass

    returncode = proc.wait()
    manifest: dict | None = None
    if manifest_path.exists():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            manifest = None

    if returncode != 0 or manifest is None or manifest.get("status") != "ok":
        detail = (manifest or {}).get("error") or "\n".join(tail[-5:])
        combined = (detail + "\n" + "\n".join(tail)).lower()
        retryable = any(hint in combined for hint in _RETRYABLE_HINTS) or returncode < 0
        raise RenderError(
            f"Blender render failed (exit {returncode}): {str(detail)[:500]}",
            kind="crash" if retryable else "render",
            retryable=retryable,
        )

    output_path = manifest.get("output_path")
    if not output_path or not Path(output_path).exists() or Path(output_path).stat().st_size == 0:
        raise RenderError("Blender finished without producing an output image.", kind="render")
    return manifest
