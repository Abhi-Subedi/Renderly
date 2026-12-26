"""Celery tasks for the regular-Python worker.

Stage 2: `process_model` extracts GLB/GLTF metadata (bounding box,
dimensions, counts) from stored bytes. It runs in the regular Python
environment and reads files through the storage abstraction — Blender
is not involved (ADR-0002; Blender arrives in Stage 4 as a subprocess).
"""

import asyncio
import logging
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.services.model_processing import ModelValidationError, extract_metadata
from app.storage import get_storage
from app.worker import celery_app

logger = logging.getLogger(__name__)


async def process_model_async(
    model_id: UUID, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    from app.models.model_asset import ModelAsset

    async with sessionmaker() as session:
        asset = await session.get(ModelAsset, model_id)
        if asset is None:
            logger.warning("process_model: model %s not found (deleted?)", model_id)
            return
        try:
            data = get_storage().read_bytes(asset.storage_key)
            meta = extract_metadata(data, asset.format)
        except Exception as exc:  # validation or storage failure → failed state
            logger.exception("Processing failed for model %s", model_id)
            asset.status = "failed"
            asset.error_message = str(exc)[:1000]
        else:
            asset.status = "ready"
            asset.mesh_count = meta.mesh_count
            asset.primitive_count = meta.primitive_count
            asset.material_count = meta.material_count
            asset.texture_count = meta.texture_count
            asset.node_count = meta.node_count
            asset.bounding_box_min = meta.bounding_box_min
            asset.bounding_box_max = meta.bounding_box_max
            asset.dimensions = meta.dimensions
            asset.error_message = None
        await session.commit()


@celery_app.task(name="app.tasks.process_model")
def process_model(model_id: str) -> str:
    # Fresh engine per task run: Celery creates a new event loop per task
    # (asyncio.run), and a cached async engine/pool is bound to the loop
    # that created it ("attached to a different loop" on reuse).
    from sqlalchemy.ext.asyncio import create_async_engine

    from app.core.config import get_settings

    async def run() -> None:
        engine = create_async_engine(get_settings().database_url)
        maker: async_sessionmaker[AsyncSession] = async_sessionmaker(
            bind=engine, expire_on_commit=False
        )
        try:
            await process_model_async(UUID(model_id), maker)
        except Exception:
            logger.exception("process_model failed unexpectedly for %s", model_id)
            try:
                from app.models.model_asset import ModelAsset

                async with maker() as session:
                    asset = await session.get(ModelAsset, UUID(model_id))
                    if asset is not None and asset.status == "processing":
                        asset.status = "failed"
                        asset.error_message = "Processing failed unexpectedly (see worker logs)."
                        await session.commit()
            except Exception:  # noqa: BLE001 — best-effort status update
                logger.exception("Could not mark model %s as failed", model_id)
        finally:
            await engine.dispose()

    asyncio.run(run())
    return "processed"


def _render_attempt(job_id: UUID, maker, engine) -> str:
    """One render attempt. Returns final status string."""
    import hashlib
    import json
    import shutil
    import tempfile
    from datetime import UTC, datetime
    from pathlib import Path

    from sqlalchemy import update as sa_update

    from app.core.config import get_settings
    from app.models.model_asset import ModelAsset
    from app.models.render_job import RenderJob, RenderOutput
    from app.schemas.scene import SceneConfig
    from app.services.rendering import RenderCancelled, RenderError, execute_blender_job
    from app.services.scene_preparation import prepare_scene
    from app.storage import get_storage

    settings = get_settings()
    storage = get_storage(settings)

    def load_job(session):
        return session.get(RenderJob, job_id)

    def set_fields(**fields) -> None:
        with maker() as session:
            job = load_job(session)
            if job is None:
                return
            for key, value in fields.items():
                setattr(job, key, value)
            session.commit()

    def is_cancelled() -> bool:
        with maker() as session:
            job = load_job(session)
            return bool(job and job.cancel_requested)

    # --- atomic claim: queued -> validating (duplicate deliveries no-op) ---
    now = datetime.now(UTC)
    with maker() as session:
        job = load_job(session)
        if job is None:
            return "missing"
        if job.status in ("completed", "partially_completed", "failed", "cancelled"):
            return job.status
        if job.cancel_requested:
            job.status = "cancelled"
            job.finished_at = now
            session.commit()
            return "cancelled"
        task_id = None
        try:
            from celery import current_task

            task_id = current_task.request.id
        except Exception:  # noqa: BLE001
            task_id = None
        result = session.execute(
            sa_update(RenderJob)
            .where(RenderJob.id == job_id, RenderJob.status == "queued")
            .values(
                status="validating",
                attempt_count=job.attempt_count + 1,
                started_at=now,
                celery_task_id=task_id,
            )
        )
        session.commit()
        if result.rowcount == 0:
            return "already-running"

    attempt = 0
    with maker() as session:
        attempt = load_job(session).attempt_count

    while True:
        workdir: str | None = None
        try:
            # --- validating ---
            with maker() as session:
                job = load_job(session)
                model = session.get(ModelAsset, job.model_id)
                if model is None:
                    raise RenderError("Model no longer exists.", kind="validation")
                if model.status != "ready":
                    raise RenderError(
                        f"Model is not ready (status={model.status}).", kind="validation"
                    )
                if not storage.exists(model.storage_key):
                    raise RenderError("Model file is missing from storage.", kind="validation")
                config = SceneConfig(**job.config)
                angle_name = job.angle_name
                job_user_id = job.user_id
                model_id = model.id
                fmt = model.format
                bbox_min, bbox_max = model.bounding_box_min, model.bounding_box_max
                storage_key = model.storage_key

            # --- processing: stage inputs + compute prepared scene ---
            set_fields(status="processing", progress=None, progress_detail="Preparing inputs")
            workdir = tempfile.mkdtemp(
                dir=settings.render_work_root or None, prefix=f"renderly-{str(job_id)[:8]}-"
            )
            model_path = Path(workdir) / f"model.{fmt}"
            model_path.write_bytes(storage.read_bytes(storage_key))
            try:
                prepared = prepare_scene(model_id, bbox_min, bbox_max, config)
            except ValueError as exc:
                raise RenderError(str(exc), kind="validation") from exc
            angle = next((a for a in prepared.angles if a.name == angle_name), prepared.angles[0])

            # AI backdrop (Stage 6): resolve + stage the stored image.
            background_image_path: str | None = None
            if config.background.type == "image":
                from app.models.ai_background import AIBackground

                if not config.background.image_id:
                    raise RenderError(
                        "Background type is 'image' but no image_id is set.", kind="validation"
                    )
                try:
                    bg_uuid = UUID(str(config.background.image_id))
                except ValueError as exc:
                    raise RenderError("Invalid background image_id.", kind="validation") from exc
                with maker() as session:
                    bg = session.get(AIBackground, bg_uuid)
                    if (
                        bg is None
                        or bg.user_id != job_user_id
                        or bg.status != "completed"
                        or not bg.storage_key
                        or not storage.exists(bg.storage_key)
                    ):
                        raise RenderError(
                            "AI background image is missing or not ready.", kind="validation"
                        )
                    bg_key = bg.storage_key
                bg_path = Path(workdir) / "background.png"
                bg_path.write_bytes(storage.read_bytes(bg_key))
                background_image_path = str(bg_path)

            # HDRI environment resolves like the backdrop (stored bytes only).
            environment_image_path: str | None = None
            env_cfg = config.environment
            if env_cfg and env_cfg.hdri_id:
                from app.models.ai_background import AIBackground

                try:
                    env_uuid = UUID(str(env_cfg.hdri_id))
                except ValueError as exc:
                    raise RenderError("Invalid HDRI environment id.", kind="validation") from exc
                with maker() as session:
                    env_bg = session.get(AIBackground, env_uuid)
                    if (
                        env_bg is None
                        or env_bg.user_id != job_user_id
                        or env_bg.status != "completed"
                        or not env_bg.storage_key
                        or not storage.exists(env_bg.storage_key)
                    ):
                        raise RenderError(
                            "HDRI environment image is missing or not ready.", kind="validation"
                        )
                    env_key = env_bg.storage_key
                env_path = Path(workdir) / "environment.png"
                env_path.write_bytes(storage.read_bytes(env_key))
                environment_image_path = str(env_path)

            out_ext = "jpg" if config.output.format == "jpeg" else "png"
            output_path = Path(workdir) / f"output.{out_ext}"
            job_payload = {
                "config": config.model_dump(mode="json"),
                "prepared": prepared.model_dump(mode="json"),
                "angle_name": angle.name,
                "model_path": str(model_path),
                "output_path": str(output_path),
                "background_image_path": background_image_path,
                "environment_image_path": environment_image_path,
            }
            job_json_path = Path(workdir) / "job.json"
            job_json_path.write_text(json.dumps(job_payload), encoding="utf-8")

            # --- rendering (subprocess; progress parsed from real output) ---
            set_fields(status="rendering", progress=0.0, progress_detail="Starting Blender")

            def on_progress(fraction: float, detail: str) -> None:
                set_fields(progress=fraction, progress_detail=detail or "Rendering")

            manifest = execute_blender_job(
                str(job_json_path),
                workdir,
                progress_callback=on_progress,
                cancel_check=is_cancelled,
            )

            # --- uploading ---
            if is_cancelled():
                raise RenderCancelled()
            set_fields(status="uploading", progress_detail="Saving output")
            hasher = hashlib.sha256()
            size = 0
            with open(output_path, "rb") as fh:
                for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                    hasher.update(chunk)
                    size += len(chunk)
            filename = f"render-{job_id}-{angle.name}.{out_ext}"
            out_key = f"render-outputs/{job_id}/{filename}"
            try:
                storage.save_file(str(output_path), out_key, "image/png")
            except Exception as exc:
                raise RenderError(
                    f"Storage upload failed: {exc}", kind="storage", retryable=True
                ) from exc

            with maker() as session:
                job = load_job(session)
                existing = (
                    session.query(RenderOutput).filter(RenderOutput.job_id == job.id).first()
                )
                if existing is not None:
                    job.status = "completed"
                    job.progress = 1.0
                    job.progress_detail = "Completed"
                    job.finished_at = datetime.now(UTC)
                    session.commit()
                    return "completed"
                session.add(
                    RenderOutput(
                        job_id=job.id,
                        user_id=job.user_id,
                        angle_name=angle.name,
                        filename=filename,
                        format=config.output.format,
                        width=int(manifest.get("width", job.width)),
                        height=int(manifest.get("height", job.height)),
                        size_bytes=size,
                        sha256=hasher.hexdigest(),
                        storage_key=out_key,
                    )
                )
                job.status = "completed"
                job.progress = 1.0
                job.progress_detail = "Completed"
                job.error_message = None
                job.blender_version = manifest.get("blender_version")
                job.finished_at = datetime.now(UTC)
                session.commit()
            return "completed"

        except RenderCancelled:
            set_fields(
                status="cancelled",
                progress_detail="Cancelled by user",
                finished_at=datetime.now(UTC),
            )
            return "cancelled"
        except RenderError as exc:
            if exc.retryable and attempt < settings.render_max_attempts:
                logger.warning(
                    "Render job %s attempt %s failed (%s); retrying", job_id, attempt, exc
                )
                attempt += 1
                set_fields(
                    status="validating",
                    progress=None,
                    progress_detail=f"Retrying after transient failure (attempt {attempt})",
                    error_message=None,
                )
                # re-claim for the next attempt
                with maker() as session:
                    job = load_job(session)
                    job.attempt_count = attempt
                    session.commit()
                continue
            set_fields(
                status="failed",
                progress_detail="Failed",
                error_message=f"[{exc.kind}] {exc}"[:2000],
                finished_at=datetime.now(UTC),
            )
            return "failed"
        finally:
            if workdir:
                shutil.rmtree(workdir, ignore_errors=True)


def _sync_batch_status(maker, job_id: UUID) -> None:
    """Recompute parent batch status/counts after a child finishes (sync)."""
    from datetime import UTC, datetime

    from app.models.render_job import RenderBatch, RenderJob
    from app.services.batch_status import FINAL_BATCH_STATUSES, compute_batch_status

    with maker() as session:
        job = session.get(RenderJob, job_id)
        if job is None or job.batch_id is None:
            return
        batch = session.get(RenderBatch, job.batch_id)
        if batch is None:
            return
        children = (
            session.query(RenderJob).filter(RenderJob.batch_id == batch.id).all()
        )
        batch.total_count = len(children)
        batch.completed_count = sum(1 for c in children if c.status == "completed")
        batch.failed_count = sum(1 for c in children if c.status == "failed")
        batch.status = compute_batch_status([c.status for c in children])
        if batch.status in FINAL_BATCH_STATUSES:
            batch.finished_at = batch.finished_at or datetime.now(UTC)
        else:
            batch.finished_at = None
        session.commit()


@celery_app.task(name="app.tasks.render_model")
def render_model(job_id: str) -> str:
    from app.db.sync_session import make_sync_sessionmaker

    engine, maker = make_sync_sessionmaker()
    try:
        result = _render_attempt(UUID(job_id), maker, engine)
        try:
            _sync_batch_status(maker, UUID(job_id))
        except Exception:  # noqa: BLE001 — batch sync must not fail the child result
            logger.exception("Failed to sync batch status for job %s", job_id)
        return result
    except Exception:  # noqa: BLE001 — last-resort: never leave job hanging
        logger.exception("render_model crashed unexpectedly for %s", job_id)
        try:
            from datetime import UTC, datetime

            from app.models.render_job import RenderJob

            with maker() as session:
                job = session.get(RenderJob, UUID(job_id))
                if job is not None and job.status not in (
                    "completed",
                    "partially_completed",
                    "failed",
                    "cancelled",
                ):
                    job.status = "failed"
                    job.error_message = "Worker crashed unexpectedly (see worker logs)."
                    job.finished_at = datetime.now(UTC)
                    session.commit()
        except Exception:  # noqa: BLE001
            logger.exception("Could not mark render job %s failed", job_id)
        try:
            _sync_batch_status(maker, UUID(job_id))
        except Exception:  # noqa: BLE001
            logger.exception("Failed to sync batch status for job %s", job_id)
        return "failed"
    finally:
        engine.dispose()


def _generate_background_sync(background_id: UUID, maker) -> str:
    import struct
    import tempfile
    from pathlib import Path

    from app.models.ai_background import AIBackground
    from app.services.ai import AIProviderError, AIUnavailable
    from app.services.ai_backgrounds import get_image_provider
    from app.storage import get_storage

    with maker() as session:
        bg = session.get(AIBackground, background_id)
        if bg is None:
            return "missing"
        if bg.status in ("completed", "failed"):
            return bg.status
        if bg.cancel_requested:
            bg.status = "failed"
            bg.error_message = "Cancelled by user."
            session.commit()
            return "failed"
        bg.status = "processing"
        session.commit()
        prompt = bg.prompt
        user_id = bg.user_id

    try:
        data = get_image_provider().generate(prompt)
    except (AIUnavailable, AIProviderError) as exc:
        with maker() as session:
            bg = session.get(AIBackground, background_id)
            if bg is not None:
                bg.status = "failed"
                bg.error_message = str(exc)[:2000]
                session.commit()
        return "failed"

    with maker() as session:
        bg = session.get(AIBackground, background_id)
        if bg is None or bg.cancel_requested:
            if bg is not None:
                bg.status = "failed"
                bg.error_message = "Cancelled by user."
                session.commit()
            return "failed"

    width = height = None
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        width, height = struct.unpack(">II", data[16:24])

    key = f"ai-backgrounds/{background_id}.png"
    with tempfile.NamedTemporaryFile(delete=False, suffix=".png") as tmp:
        tmp.write(data)
        tmp_path = tmp.name
    try:
        get_storage().save_file(tmp_path, key, "image/png")
    except Exception as exc:  # noqa: BLE001
        logger.exception("Failed to store AI background %s", background_id)
        with maker() as session:
            bg = session.get(AIBackground, background_id)
            if bg is not None:
                bg.status = "failed"
                bg.error_message = f"Storage upload failed: {exc}"[:2000]
                session.commit()
        return "failed"
    finally:
        Path(tmp_path).unlink(missing_ok=True)

    with maker() as session:
        bg = session.get(AIBackground, background_id)
        bg.status = "completed"
        bg.storage_key = key
        bg.width = width
        bg.height = height
        bg.error_message = None
        bg.user_id = user_id
        session.commit()
    return "completed"


@celery_app.task(name="app.tasks.generate_ai_background")
def generate_ai_background(background_id: str) -> str:
    from app.db.sync_session import make_sync_sessionmaker

    engine, maker = make_sync_sessionmaker()
    try:
        return _generate_background_sync(UUID(background_id), maker)
    except Exception:  # noqa: BLE001
        logger.exception("generate_ai_background crashed for %s", background_id)
        return "failed"
    finally:
        engine.dispose()


@celery_app.task(name="app.tasks.ping")
def ping() -> str:
    return "pong"


# Kept for import-time validation errors surfaced to the upload endpoint.
__all__ = [
    "ping",
    "process_model",
    "process_model_async",
    "render_model",
    "ModelValidationError",
]
