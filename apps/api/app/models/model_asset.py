"""Uploaded 3D model asset (Stage 2).

`status` lifecycle: processing → ready | failed. Metadata fields are
filled by the Celery processing task (`app/services/model_processing.py`).
Ownership is enforced via both `project_id` (cascade) and `user_id`.
"""

from uuid import UUID

from sqlalchemy import BigInteger, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.db.base import Base, TimestampMixin, UuidPkMixin

# JSONB on PostgreSQL, plain JSON elsewhere (SQLite in tests). Portable
# variant keeps migrations/tests identical across both.
JsonType = JSON().with_variant(JSONB, "postgresql")


class ModelAsset(UuidPkMixin, TimestampMixin, Base):
    __tablename__ = "model_assets"

    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    format: Mapped[str] = mapped_column(String(8), nullable=False)  # glb | gltf
    content_type: Mapped[str] = mapped_column(
        String(120), nullable=False, default="application/octet-stream"
    )
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="processing", index=True
    )

    # Processing metadata (filled asynchronously; nullable until ready/failed)
    mesh_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    primitive_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    material_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    texture_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    node_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bounding_box_min: Mapped[list | None] = mapped_column(JsonType, nullable=True)
    bounding_box_max: Mapped[list | None] = mapped_column(JsonType, nullable=True)
    dimensions: Mapped[list | None] = mapped_column(JsonType, nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(1000), nullable=True)

    # Stage 3: saved shared SceneConfig + last prepared scene for this model.
    scene_config: Mapped[dict | None] = mapped_column(JsonType, nullable=True)
    prepared_scene: Mapped[dict | None] = mapped_column(JsonType, nullable=True)
