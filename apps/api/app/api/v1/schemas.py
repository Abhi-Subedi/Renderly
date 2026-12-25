"""Request/response schemas for API v1 (Pydantic v2)."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=1000)


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    name: str
    description: str | None
    created_at: datetime
    updated_at: datetime


class ModelResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    user_id: UUID
    original_filename: str
    format: str
    content_type: str
    size_bytes: int
    sha256: str
    status: str
    mesh_count: int | None = None
    primitive_count: int | None = None
    material_count: int | None = None
    texture_count: int | None = None
    node_count: int | None = None
    bounding_box_min: list[float] | None = None
    bounding_box_max: list[float] | None = None
    dimensions: list[float] | None = None
    error_message: str | None = None
    scene_config: dict | None = None
    created_at: datetime
    updated_at: datetime
