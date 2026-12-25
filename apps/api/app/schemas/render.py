"""Render job request/response schemas (Stage 4)."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.scene import SceneConfig


class RenderJobCreate(BaseModel):
    model_id: UUID
    config: SceneConfig | None = None  # defaults to model's saved/default config
    angle_name: str | None = Field(default=None, max_length=64)


class RenderJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    model_id: UUID
    user_id: UUID
    status: str
    angle_name: str
    engine: str
    width: int
    height: int
    progress: float | None = None
    progress_detail: str | None = None
    attempt_count: int
    blender_version: str | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class RenderOutputResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    job_id: UUID
    angle_name: str
    filename: str
    format: str
    width: int
    height: int
    size_bytes: int
    sha256: str
    download_url: str
    created_at: datetime


class RenderResultsResponse(BaseModel):
    job_id: UUID
    status: str
    outputs: list[RenderOutputResponse]
