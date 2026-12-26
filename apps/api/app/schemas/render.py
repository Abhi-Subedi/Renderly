"""Render job request/response schemas (Stage 4)."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.scene import SceneConfig


class RenderJobCreate(BaseModel):
    model_id: UUID
    config: SceneConfig | None = None  # defaults to model's saved/default config
    preset_id: str | None = Field(default=None, max_length=64)
    angle_name: str | None = Field(default=None, max_length=64)


class RenderJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    model_id: UUID
    batch_id: UUID | None = None
    user_id: UUID
    status: str
    angle_name: str
    preset_id: str | None = None
    preset_version: str | None = None
    project_id: UUID | None = None
    output_count: int = 0
    thumbnail_url: str | None = None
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


class PresetThumbnail(BaseModel):
    icon: str
    background_color: str
    gradient_from: str
    gradient_to: str


class PresetResponse(BaseModel):
    id: str
    name: str
    description: str
    category: str
    version: str
    source: str = "builtin"
    thumbnail: PresetThumbnail
    config: SceneConfig


class UserPresetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    config: SceneConfig


class RenderBatchCreate(BaseModel):
    model_id: UUID
    config: SceneConfig | None = None
    preset_id: str | None = Field(default=None, max_length=64)
    angle_names: list[str] = Field(min_length=1, max_length=12)


class RenderBatchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    model_id: UUID
    user_id: UUID
    status: str
    preset_id: str | None = None
    preset_version: str | None = None
    total_count: int
    completed_count: int
    failed_count: int
    config: dict = Field(default_factory=dict)
    job_ids: list[UUID] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
    finished_at: datetime | None = None


class RenderBatchResultsResponse(BaseModel):
    batch: RenderBatchResponse
    jobs: list[RenderJobResponse]
    outputs: list[RenderOutputResponse]
