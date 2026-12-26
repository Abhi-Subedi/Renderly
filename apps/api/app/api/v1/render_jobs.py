"""Render job endpoints (Stage 4).

Submission never renders in-request: it validates, persists a queued job,
and enqueues the Celery `rendering` queue (consumed by the dedicated
blender-worker). Idempotency-Key header makes retries safe: the same key
for the same user returns the existing job instead of a duplicate render.
"""

import logging
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.v1.models import get_owned_model
from app.core.config import get_settings
from app.db.session import get_db_session
from app.models.model_asset import ModelAsset
from app.models.render_job import RenderJob, RenderOutput
from app.models.user import User
from app.schemas.render import (
    RenderJobCreate,
    RenderJobResponse,
    RenderOutputResponse,
    RenderResultsResponse,
)
from app.schemas.scene import SceneConfig, default_scene_config
from app.services.scene_preparation import prepare_scene
from app.storage import get_storage

logger = logging.getLogger(__name__)

router = APIRouter(tags=["render-jobs"])

_FINAL = ("completed", "partially_completed", "failed", "cancelled")


async def resolve_preset(db: AsyncSession, user: User, preset_id: str) -> dict | None:
    """Built-in preset by slug, or the user's custom preset by UUID."""
    from app.models.user_preset import UserPreset
    from app.services.presets import get_preset

    builtin = get_preset(preset_id)
    if builtin is not None:
        return builtin
    try:
        preset_uuid = UUID(preset_id)
    except ValueError:
        return None
    row = await db.get(UserPreset, preset_uuid)
    if row is None or row.user_id != user.id:
        return None
    return {
        "id": str(row.id),
        "name": row.name,
        "version": "custom-1",
        "config": row.config,
    }


async def get_owned_job(db: AsyncSession, job_id: UUID, user: User) -> RenderJob:
    job = await db.get(RenderJob, job_id)
    if job is None or job.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Render job not found")
    return job


def _validate_render_limits(config: SceneConfig) -> None:
    settings = get_settings()
    pixels = config.output.width * config.output.height
    if pixels > settings.render_max_pixels:
        max_dim = int(settings.render_max_pixels**0.5)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Output {config.output.width}x{config.output.height} exceeds the maximum "
            f"{settings.render_max_pixels} pixels (≈{max_dim}x{max_dim}).",
        )
    if config.quality.engine == "eevee" and config.quality.samples > 512:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Eevee samples must be <= 512 for render jobs.",
        )
    if config.quality.engine == "cycles" and config.quality.samples > 1024:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Cycles samples must be <= 1024 for render jobs.",
        )


async def _enqueue_render(job_id: UUID) -> None:
    settings = get_settings()
    if settings.celery_task_always_eager:
        # Tests/no-broker dev: run the same task code in a thread (it blocks
        # on the Blender subprocess by design).
        import asyncio

        from app.tasks import render_model

        await asyncio.to_thread(lambda: render_model.apply(args=[str(job_id)]).get())
        return
    from app.tasks import render_model

    render_model.delay(str(job_id))


@router.post("", response_model=RenderJobResponse, status_code=status.HTTP_201_CREATED)
async def create_render_job(
    payload: RenderJobCreate,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> RenderJob | Response:

    if idempotency_key:
        existing = await db.scalar(
            select(RenderJob).where(
                RenderJob.user_id == user.id,
                RenderJob.idempotency_key == idempotency_key,
            )
        )
        if existing is not None:
            return Response(
                content=RenderJobResponse.model_validate(existing).model_dump_json(),
                media_type="application/json",
                status_code=status.HTTP_200_OK,
            )

    model = await get_owned_model(db, payload.model_id, user)
    if model.status != "ready":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Model is not ready for rendering (status={model.status}).",
        )

    preset = None
    if payload.preset_id:
        preset = await resolve_preset(db, user, payload.preset_id)
        if preset is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Preset '{payload.preset_id}' not found",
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

    angle_name = payload.angle_name or config.angles[0].name
    if angle_name not in {a.name for a in config.angles}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unknown camera angle '{angle_name}'. "
            f"Available: {', '.join(a.name for a in config.angles)}.",
        )

    # Fail fast if the model can't be prepared (e.g. missing bbox).
    try:
        prepare_scene(model.id, model.bounding_box_min, model.bounding_box_max, config)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    job = RenderJob(
        model_id=model.id,
        user_id=user.id,
        status="queued",
        config=config.model_dump(mode="json"),
        angle_name=angle_name,
        preset_id=preset["id"] if preset else None,
        preset_version=preset["version"] if preset else None,
        engine=config.quality.engine,
        width=config.output.width,
        height=config.output.height,
        idempotency_key=idempotency_key,
    )
    db.add(job)
    try:
        await db.commit()
    except IntegrityError:
        # Race on the idempotency unique constraint: return the winner.
        await db.rollback()
        if idempotency_key:
            existing = await db.scalar(
                select(RenderJob).where(
                    RenderJob.user_id == user.id,
                    RenderJob.idempotency_key == idempotency_key,
                )
            )
            if existing is not None:
                return Response(
                    content=RenderJobResponse.model_validate(existing).model_dump_json(),
                    media_type="application/json",
                    status_code=status.HTTP_200_OK,
                )
        raise
    await db.refresh(job)

    await _enqueue_render(job.id)
    await db.refresh(job)
    return job


@router.get("", response_model=list[RenderJobResponse])
async def list_render_jobs(
    limit: int = Query(default=20, ge=1, le=50),
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> list[RenderJobResponse]:
    """Recent render jobs for the current user (dashboard)."""
    result = await db.execute(
        select(RenderJob)
        .where(RenderJob.user_id == user.id)
        .order_by(RenderJob.created_at.desc())
        .limit(limit)
    )
    responses: list[RenderJobResponse] = []
    for job in result.scalars().all():
        response = RenderJobResponse.model_validate(job)
        model = await db.get(ModelAsset, job.model_id)
        response.project_id = model.project_id if model else None
        out_result = await db.execute(
            select(RenderOutput)
            .where(RenderOutput.job_id == job.id)
            .order_by(RenderOutput.created_at)
        )
        outputs = list(out_result.scalars().all())
        response.output_count = len(outputs)
        if outputs:
            first = outputs[0]
            response.thumbnail_url = f"/api/v1/render-jobs/{job.id}/outputs/{first.id}/content"
        responses.append(response)
    return responses


@router.get("/{job_id}", response_model=RenderJobResponse)
async def get_render_job(
    job_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> RenderJob:
    return await get_owned_job(db, job_id, user)


@router.get("/{job_id}/results", response_model=RenderResultsResponse)
async def get_render_results(
    job_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> RenderResultsResponse:
    job = await get_owned_job(db, job_id, user)
    result = await db.execute(
        select(RenderOutput)
        .where(RenderOutput.job_id == job.id)
        .order_by(RenderOutput.created_at.asc())
    )
    outputs = [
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
            download_url=f"/api/v1/render-jobs/{job.id}/outputs/{o.id}/content",
            created_at=o.created_at,
        )
        for o in result.scalars().all()
    ]
    return RenderResultsResponse(job_id=job.id, status=job.status, outputs=outputs)


@router.get("/{job_id}/outputs/{output_id}/content")
async def download_render_output(
    job_id: UUID,
    output_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> Response:
    job = await get_owned_job(db, job_id, user)
    output = await db.get(RenderOutput, output_id)
    if output is None or output.job_id != job.id or output.user_id != job.user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Output not found")
    try:
        data = get_storage().read_bytes(output.storage_key)
    except FileNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Output file is missing from storage."
        ) from None
    return Response(
        content=data,
        media_type="image/png",
        headers={"Content-Disposition": f'attachment; filename="{output.filename}"'},
    )


@router.delete(
    "/{job_id}/outputs/{output_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_render_output(
    job_id: UUID,
    output_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> Response:
    job = await get_owned_job(db, job_id, user)
    output = await db.get(RenderOutput, output_id)
    if output is None or output.job_id != job.id or output.user_id != job.user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Output not found")
    try:
        get_storage().delete(output.storage_key)
    except Exception:  # noqa: BLE001 — row deletion must not be blocked
        logger.exception("Failed to delete stored output %s", output.id)
    await db.delete(output)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{job_id}/cancel", response_model=RenderJobResponse)
async def cancel_render_job(
    job_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> RenderJob:
    job = await get_owned_job(db, job_id, user)
    if job.status in _FINAL:
        return job  # idempotent: cancelling a finished job is a no-op
    job.cancel_requested = True
    if job.status == "queued":
        # Not picked up yet — finalize now. A late task delivery sees the
        # cancelled state and no-ops (idempotent claim).
        job.status = "cancelled"
        job.progress_detail = "Cancelled before start"
        job.finished_at = datetime.now(UTC)
    else:
        job.progress_detail = "Cancelling…"
    await db.commit()
    await db.refresh(job)
    return job
