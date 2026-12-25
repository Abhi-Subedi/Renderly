"""Project endpoints (minimal CRUD needed by Stage 2 upload/viewer).

Full project history/UX polish is Stage 7; these endpoints exist so a
real project can own uploaded models today.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.schemas import ModelResponse, ProjectCreate, ProjectResponse
from app.db.session import get_db_session
from app.models.model_asset import ModelAsset
from app.models.project import Project
from app.services.users import get_or_create_stub_user

router = APIRouter(tags=["projects"])


async def get_owned_project(db: AsyncSession, project_id: UUID) -> Project:
    user = await get_or_create_stub_user(db)
    project = await db.get(Project, project_id)
    if project is None or project.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return project


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_project(
    payload: ProjectCreate, db: AsyncSession = Depends(get_db_session)
) -> Project:
    user = await get_or_create_stub_user(db)
    project = Project(user_id=user.id, name=payload.name, description=payload.description)
    db.add(project)
    await db.commit()
    await db.refresh(project)
    return project


@router.get("", response_model=list[ProjectResponse])
async def list_projects(db: AsyncSession = Depends(get_db_session)) -> list[Project]:
    user = await get_or_create_stub_user(db)
    result = await db.execute(
        select(Project).where(Project.user_id == user.id).order_by(Project.created_at.desc())
    )
    return list(result.scalars().all())


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: UUID, db: AsyncSession = Depends(get_db_session)
) -> Project:
    return await get_owned_project(db, project_id)


@router.get("/{project_id}/models", response_model=list[ModelResponse])
async def list_project_models(
    project_id: UUID, db: AsyncSession = Depends(get_db_session)
) -> list[ModelAsset]:
    await get_owned_project(db, project_id)
    result = await db.execute(
        select(ModelAsset)
        .where(ModelAsset.project_id == project_id)
        .order_by(ModelAsset.created_at.desc())
    )
    return list(result.scalars().all())
