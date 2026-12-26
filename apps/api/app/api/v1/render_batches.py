"""Multi-angle batch rendering endpoints (Stage 5).

One POST creates one parent batch + one child render job per selected
camera angle, all sharing the identical config snapshot (same preset
version, lighting, background, output — only the camera differs).
Children are tracked independently: partial success, per-angle failure,
retry-failed, cancel, ZIP download of everything completed.
"""

import copy
import json
import logging
import tempfile
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.background import BackgroundTask

from app.api.deps import get_current_user
from app.api.v1.models import get_owned_model
from app.api.v1.render_jobs import _enqueue_render, _validate_render_limits, resolve_preset
from app.db.session import get_db_session
from app.models.render_job import RenderBatch, RenderJob, RenderOutput
from app.models.user import User
from app.schemas.render import (
    RenderBatchCreate,
    RenderBatchResponse,
    RenderBatchResultsResponse,
    RenderJobResponse,
    RenderOutputResponse,
)
from app.schemas.scene import SceneConfig, default_scene_config
from app.services.batch_status import (
    FINAL_BATCH_STATUSES,
    FINAL_CHILD_STATUSES,
    compute_batch_status,
)
from app.services.scene_preparation import prepare_scene
from app.storage import get_storage

logger = logging.getLogger(__name__)

router = APIRouter(tags=["render-batches"])

_FINAL_CHILD = FINAL_CHILD_STATUSES
_FINAL_BATCH = FINAL_BATCH_STATUSES


def _recompute_batch_sync(batch_id: UUID) -> dict | None:
    """Sync recompute in its own engine/session (workers commit elsewhere)."""
    from app.db.sync_session import make_sync_sessionmaker

    engine, maker = make_sync_sessionmaker()
    try:
        with maker() as session:
            batch = session.get(RenderBatch, batch_id)
            if batch is None:
                return None
            children = (
                session.query(RenderJob).filter(RenderJob.batch_id == batch_id).all()
            )
            batch.total_count = len(children)
            batch.completed_count = sum(1 for c in children if c.status == "completed")
            batch.failed_count = sum(1 for c in children if c.status == "failed")
            new_status = compute_batch_status([c.status for c in children])
            batch.status = new_status
            if new_status in _FINAL_BATCH:
                batch.finished_at = batch.finished_at or datetime.now(UTC)
            else:
                batch.finished_at = None
            session.commit()
            session.refresh(batch)
            return {
                "status": batch.status,
                "total_count": batch.total_count,
                "completed_count": batch.completed_count,
                "failed_count": batch.failed_count,
                "finished_at": batch.finished_at,
                "updated_at": batch.updated_at,
            }
    finally:
        engine.dispose()


async def recompute_batch(db: AsyncSession, batch: RenderBatch) -> RenderBatch:
    import asyncio

    fields = await asyncio.to_thread(_recompute_batch_sync, batch.id)
    if fields:
        for key, value in fields.items():
            setattr(batch, key, value)
    return batch


async def get_owned_batch(db: AsyncSession, batch_id: UUID, user: User) -> RenderBatch:
    batch = await db.get(RenderBatch, batch_id)
    if batch is None or batch.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Render batch not found")
    return batch


async def _batch_response(db: AsyncSession, batch: RenderBatch) -> RenderBatchResponse:
    await recompute_batch(db, batch)
    result = await db.execute(
        select(RenderJob.id).where(RenderJob.batch_id == batch.id).order_by(RenderJob.created_at)
    )
    return RenderBatchResponse(
        id=batch.id,
        model_id=batch.model_id,
        user_id=batch.user_id,
        status=batch.status,
        preset_id=batch.preset_id,
        preset_version=batch.preset_version,
        total_count=batch.total_count,
        completed_count=batch.completed_count,
        failed_count=batch.failed_count,
        config=batch.config or {},
        job_ids=list(result.scalars().all()),
        created_at=batch.created_at,
        updated_at=batch.updated_at,
        finished_at=batch.finished_at,
    )


@router.post("", response_model=RenderBatchResponse, status_code=status.HTTP_201_CREATED)
async def create_render_batch(
    payload: RenderBatchCreate,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> RenderBatchResponse:
    model = await get_owned_model(db, payload.model_id, user)
    if model.status != "ready":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Model is not ready for rendering (status={model.status}).",
        )

    preset = (
        await resolve_preset(db, user, payload.preset_id) if payload.preset_id else None
    )
    if payload.preset_id and preset is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Preset '{payload.preset_id}' not found"
        )

    if payload.config is not None:
        config = payload.config
    elif preset is not None:
        config = SceneConfig(**preset["config"])
    elif model.scene_config:
        config = SceneConfig(**model.scene_config)
    else:
        config = default_scene_config()

    _validate_render_limits(config)

    if len(set(payload.angle_names)) != len(payload.angle_names):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Duplicate camera angles selected.",
        )
    known = {a.name for a in config.angles}
    unknown = [n for n in payload.angle_names if n not in known]
    if unknown:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Unknown camera angle(s): {', '.join(unknown)}. "
                f"Available: {', '.join(sorted(known))}."
            ),
        )

    try:
        prepare_scene(model.id, model.bounding_box_min, model.bounding_box_max, config)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    config_snapshot = config.model_dump(mode="json")
    batch = RenderBatch(
        model_id=model.id,
        user_id=user.id,
        status="queued",
        preset_id=preset["id"] if preset else None,
        preset_version=preset["version"] if preset else None,
        config=copy.deepcopy(config_snapshot),
        total_count=len(payload.angle_names),
    )
    db.add(batch)
    await db.flush()

    jobs: list[RenderJob] = []
    for angle_name in payload.angle_names:
        job = RenderJob(
            model_id=model.id,
            batch_id=batch.id,
            user_id=user.id,
            status="queued",
            config=copy.deepcopy(config_snapshot),
            angle_name=angle_name,
            preset_id=batch.preset_id,
            preset_version=batch.preset_version,
            engine=config.quality.engine,
            width=config.output.width,
            height=config.output.height,
        )
        db.add(job)
        jobs.append(job)
    await db.commit()
    await db.refresh(batch)

    for job in jobs:
        await _enqueue_render(job.id)

    return await _batch_response(db, batch)


@router.get("/by-model/{model_id}", response_model=list[RenderBatchResponse])
async def list_model_batches(
    model_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> list[RenderBatchResponse]:
    """All batches for a model, newest first (workspace restores the latest)."""
    await get_owned_model(db, model_id, user)
    result = await db.execute(
        select(RenderBatch)
        .where(RenderBatch.model_id == model_id)
        .order_by(RenderBatch.created_at.desc())
        .limit(10)
    )
    responses = []
    for batch in result.scalars().all():
        responses.append(await _batch_response(db, batch))
    return responses


@router.get("/{batch_id}", response_model=RenderBatchResponse)
async def get_render_batch(
    batch_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> RenderBatchResponse:
    return await _batch_response(db, await get_owned_batch(db, batch_id, user))


@router.get("/{batch_id}/results", response_model=RenderBatchResultsResponse)
async def get_batch_results(
    batch_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> RenderBatchResultsResponse:
    batch = await get_owned_batch(db, batch_id, user)
    batch_response = await _batch_response(db, batch)
    jobs_result = await db.execute(
        select(RenderJob).where(RenderJob.batch_id == batch.id).order_by(RenderJob.created_at)
    )
    jobs = list(jobs_result.scalars().all())
    job_ids = [j.id for j in jobs]
    outputs: list[RenderOutput] = []
    if job_ids:
        out_result = await db.execute(
            select(RenderOutput)
            .where(RenderOutput.job_id.in_(job_ids))
            .order_by(RenderOutput.angle_name, RenderOutput.created_at)
        )
        outputs = list(out_result.scalars().all())
    return RenderBatchResultsResponse(
        batch=batch_response,
        jobs=[RenderJobResponse.model_validate(j) for j in jobs],
        outputs=[
            RenderOutputResponse(
                id=o.id,
                job_id=o.job_id,
                angle_name=o.angle_name,
                filename=o.filename,
                format=o.format,
                width=o.width,
                height=o.height,
                size_bytes=o.size_bytes,
                sha256=o.sha256,
                download_url=f"/api/v1/render-jobs/{o.job_id}/outputs/{o.id}/content",
                created_at=o.created_at,
            )
            for o in outputs
        ],
    )


@router.post("/{batch_id}/cancel", response_model=RenderBatchResponse)
async def cancel_render_batch(
    batch_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> RenderBatchResponse:
    batch = await get_owned_batch(db, batch_id, user)
    jobs_result = await db.execute(select(RenderJob).where(RenderJob.batch_id == batch.id))
    for job in jobs_result.scalars().all():
        if job.status in _FINAL_CHILD:
            continue
        job.cancel_requested = True
        if job.status == "queued":
            job.status = "cancelled"
            job.progress_detail = "Cancelled before start"
            job.finished_at = datetime.now(UTC)
        else:
            job.progress_detail = "Cancelling…"
    await db.commit()
    return await _batch_response(db, batch)


@router.post("/{batch_id}/retry-failed", response_model=RenderBatchResponse)
async def retry_failed_in_batch(
    batch_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> RenderBatchResponse:
    batch = await get_owned_batch(db, batch_id, user)
    jobs_result = await db.execute(
        select(RenderJob).where(
            RenderJob.batch_id == batch.id, RenderJob.status == "failed"
        )
    )
    failed_jobs = list(jobs_result.scalars().all())
    for job in failed_jobs:
        job.status = "queued"
        job.attempt_count = 0
        job.error_message = None
        job.progress = None
        job.progress_detail = None
        job.cancel_requested = False
        job.started_at = None
        job.finished_at = None
    if failed_jobs:
        batch.status = "queued"
        batch.finished_at = None
        batch.error_message = None
        await db.commit()
        for job in failed_jobs:
            await _enqueue_render(job.id)
    return await _batch_response(db, batch)


@router.get("/{batch_id}/download-zip")
async def download_batch_zip(
    batch_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> FileResponse:
    batch = await get_owned_batch(db, batch_id, user)
    jobs_result = await db.execute(select(RenderJob.id).where(RenderJob.batch_id == batch.id))
    job_ids = list(jobs_result.scalars().all())
    outputs: list[RenderOutput] = []
    if job_ids:
        out_result = await db.execute(
            select(RenderOutput)
            .where(RenderOutput.job_id.in_(job_ids))
            .order_by(RenderOutput.angle_name)
        )
        outputs = list(out_result.scalars().all())
    if not outputs:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="No completed renders to download yet."
        )

    storage = get_storage()
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".zip")
    tmp.close()
    manifest = {
        "batch_id": str(batch.id),
        "model_id": str(batch.model_id),
        "preset_id": batch.preset_id,
        "preset_version": batch.preset_version,
        "files": [
            {"angle": o.angle_name, "filename": o.filename, "sha256": o.sha256} for o in outputs
        ],
    }
    with zipfile.ZipFile(tmp.name, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for output in outputs:
            zf.writestr(
                f"{output.angle_name}-{output.filename}",
                storage.read_bytes(output.storage_key),
            )
        zf.writestr("manifest.json", json.dumps(manifest, indent=2))
    return FileResponse(
        tmp.name,
        media_type="application/zip",
        filename=f"renderly-batch-{batch.id}.zip",
        background=BackgroundTask(Path(tmp.name).unlink, missing_ok=True),
    )
