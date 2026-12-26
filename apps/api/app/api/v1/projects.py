"""Project endpoints (Stage 7): CRUD + history, ownership-enforced."""

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.v1.schemas import (
    ModelResponse,
    ProjectCreate,
    ProjectHistoryResponse,
    ProjectResponse,
    ProjectUpdate,
)
from app.db.session import get_db_session
from app.models.ai_background import AIBackground, AISceneProposal
from app.models.model_asset import ModelAsset
from app.models.project import Project
from app.models.render_job import RenderBatch, RenderJob, RenderOutput
from app.models.user import User
from app.schemas.ai import BackgroundResponse
from app.schemas.render import (
    RenderBatchResponse,
    RenderJobResponse,
)
from app.services.batch_status import compute_batch_status
from app.storage import get_storage

logger = logging.getLogger(__name__)

router = APIRouter(tags=["projects"])


async def get_owned_project(db: AsyncSession, project_id: UUID, user: User) -> Project:
    project = await db.get(Project, project_id)
    if project is None or project.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return project


async def _with_counts(db: AsyncSession, project: Project) -> ProjectResponse:
    model_count = await db.scalar(
        select(func.count()).select_from(ModelAsset).where(ModelAsset.project_id == project.id)
    )
    render_count = await db.scalar(
        select(func.count())
        .select_from(RenderJob)
        .join(ModelAsset, RenderJob.model_id == ModelAsset.id)
        .where(ModelAsset.project_id == project.id)
    )
    response = ProjectResponse.model_validate(project)
    response.model_count = int(model_count or 0)
    response.render_count = int(render_count or 0)
    return response


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_project(
    payload: ProjectCreate,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> ProjectResponse:
    project = Project(user_id=user.id, name=payload.name, description=payload.description)
    db.add(project)
    await db.commit()
    await db.refresh(project)
    return await _with_counts(db, project)


@router.get("", response_model=list[ProjectResponse])
async def list_projects(
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> list[ProjectResponse]:
    result = await db.execute(
        select(Project).where(Project.user_id == user.id).order_by(Project.created_at.desc())
    )
    return [await _with_counts(db, p) for p in result.scalars().all()]


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> ProjectResponse:
    return await _with_counts(db, await get_owned_project(db, project_id, user))


@router.patch("/{project_id}", response_model=ProjectResponse)
async def rename_project(
    project_id: UUID,
    payload: ProjectUpdate,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> ProjectResponse:
    if payload.name is None and payload.description is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Provide a new name and/or description.",
        )
    project = await get_owned_project(db, project_id, user)
    if payload.name is not None:
        project.name = payload.name
    if payload.description is not None:
        project.description = payload.description
    await db.commit()
    await db.refresh(project)
    return await _with_counts(db, project)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    project_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> Response:
    project = await get_owned_project(db, project_id, user)

    # Best-effort storage cleanup for everything the cascade will remove.
    storage = get_storage()
    model_ids_result = await db.execute(
        select(ModelAsset.id, ModelAsset.storage_key).where(ModelAsset.project_id == project.id)
    )
    model_rows = model_ids_result.all()
    model_ids = [row[0] for row in model_rows]
    keys = [row[1] for row in model_rows]
    if model_ids:
        out_result = await db.execute(
            select(RenderOutput.storage_key)
            .join(RenderJob, RenderOutput.job_id == RenderJob.id)
            .where(RenderJob.model_id.in_(model_ids))
        )
        keys.extend(out_result.scalars().all())
        bg_result = await db.execute(
            select(AIBackground.storage_key).where(
                AIBackground.model_id.in_(model_ids), AIBackground.storage_key.is_not(None)
            )
        )
        keys.extend(bg_result.scalars().all())
    for key in keys:
        try:
            storage.delete(key)
        except Exception:  # noqa: BLE001
            logger.exception("Failed to delete stored object %s during project delete", key)

    # Explicit child deletion (FK cascades are not enforced by SQLite
    # without PRAGMA foreign_keys=ON; this keeps behavior identical everywhere).
    if model_ids:
        job_rows = await db.execute(select(RenderJob.id).where(RenderJob.model_id.in_(model_ids)))
        job_ids = list(job_rows.scalars().all())
        if job_ids:
            out_rows = await db.execute(
                select(RenderOutput).where(RenderOutput.job_id.in_(job_ids))
            )
            for output in out_rows.scalars().all():
                await db.delete(output)
            await db.flush()
            for job_id in job_ids:
                job = await db.get(RenderJob, job_id)
                if job is not None:
                    await db.delete(job)
            await db.flush()
        batch_rows = await db.execute(
            select(RenderBatch).where(RenderBatch.model_id.in_(model_ids))
        )
        for batch in batch_rows.scalars().all():
            await db.delete(batch)
        bg_rows = await db.execute(select(AIBackground).where(AIBackground.model_id.in_(model_ids)))
        for bg in bg_rows.scalars().all():
            await db.delete(bg)
        prop_rows = await db.execute(
            select(AISceneProposal).where(AISceneProposal.model_id.in_(model_ids))
        )
        for proposal in prop_rows.scalars().all():
            await db.delete(proposal)
        await db.flush()
        for model_id in model_ids:
            model = await db.get(ModelAsset, model_id)
            if model is not None:
                await db.delete(model)
        await db.flush()

    await db.delete(project)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{project_id}/history", response_model=ProjectHistoryResponse)
async def get_project_history(
    project_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> ProjectHistoryResponse:
    project = await get_owned_project(db, project_id, user)

    models_result = await db.execute(
        select(ModelAsset)
        .where(ModelAsset.project_id == project.id)
        .order_by(ModelAsset.created_at.desc())
        .limit(50)
    )
    models = list(models_result.scalars().all())
    model_ids = [m.id for m in models]

    jobs: list[RenderJob] = []
    batches: list[RenderBatch] = []
    backgrounds: list[AIBackground] = []
    proposals: list[AISceneProposal] = []
    if model_ids:
        jobs_result = await db.execute(
            select(RenderJob)
            .where(RenderJob.model_id.in_(model_ids))
            .order_by(RenderJob.created_at.desc())
            .limit(50)
        )
        jobs = list(jobs_result.scalars().all())
        batches_result = await db.execute(
            select(RenderBatch)
            .where(RenderBatch.model_id.in_(model_ids))
            .order_by(RenderBatch.created_at.desc())
            .limit(50)
        )
        batches = list(batches_result.scalars().all())
        bg_result = await db.execute(
            select(AIBackground)
            .where(AIBackground.model_id.in_(model_ids))
            .order_by(AIBackground.created_at.desc())
            .limit(50)
        )
        backgrounds = list(bg_result.scalars().all())
        prop_result = await db.execute(
            select(AISceneProposal)
            .where(AISceneProposal.model_id.in_(model_ids))
            .order_by(AISceneProposal.created_at.desc())
            .limit(50)
        )
        proposals = list(prop_result.scalars().all())

    batch_responses: list[RenderBatchResponse] = []
    for batch in batches:
        children_result = await db.execute(
            select(RenderJob.status).where(RenderJob.batch_id == batch.id)
        )
        child_statuses = list(children_result.scalars().all())
        job_ids_result = await db.execute(
            select(RenderJob.id)
            .where(RenderJob.batch_id == batch.id)
            .order_by(RenderJob.created_at)
        )
        batch_responses.append(
            RenderBatchResponse(
                id=batch.id,
                model_id=batch.model_id,
                user_id=batch.user_id,
                status=compute_batch_status(child_statuses),
                preset_id=batch.preset_id,
                preset_version=batch.preset_version,
                total_count=len(child_statuses),
                completed_count=child_statuses.count("completed"),
                failed_count=child_statuses.count("failed"),
                config=batch.config or {},
                job_ids=list(job_ids_result.scalars().all()),
                created_at=batch.created_at,
                updated_at=batch.updated_at,
                finished_at=batch.finished_at,
            )
        )

    return ProjectHistoryResponse(
        project=await _with_counts(db, project),
        models=[ModelResponse.model_validate(m) for m in models],
        render_jobs=[RenderJobResponse.model_validate(j) for j in jobs],
        render_batches=batch_responses,
        ai_backgrounds=[BackgroundResponse.model_validate(b) for b in backgrounds],
        ai_proposals=[
            {
                "id": str(p.id),
                "model_id": str(p.model_id) if p.model_id else None,
                "prompt": p.prompt,
                "summary": p.summary,
                "created_at": p.created_at.isoformat(),
            }
            for p in proposals
        ],
    )


@router.get("/{project_id}/models", response_model=list[ModelResponse])
async def list_project_models(
    project_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> list[ModelAsset]:
    await get_owned_project(db, project_id, user)
    result = await db.execute(
        select(ModelAsset)
        .where(ModelAsset.project_id == project_id)
        .order_by(ModelAsset.created_at.desc())
    )
    return list(result.scalars().all())
