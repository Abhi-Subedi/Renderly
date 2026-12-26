"""Render job + output models (Stage 4).

Lifecycle: queued → validating → processing → rendering → uploading →
completed | partially_completed | failed | cancelled. (partially_completed
is reserved for multi-angle jobs in Stage 5; Stage 4 jobs produce one PNG.)

Idempotency: `idempotency_key` is unique per user when provided — a repeat
POST with the same key returns the existing job instead of executing (and
eventually billing) twice. The task also claims jobs atomically
(queued → validating) so duplicate deliveries cannot render twice.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UuidPkMixin
from app.models.model_asset import JsonType

JOB_STATUSES = (
    "queued",
    "validating",
    "processing",
    "rendering",
    "uploading",
    "completed",
    "partially_completed",
    "failed",
    "cancelled",
)


class RenderJob(UuidPkMixin, TimestampMixin, Base):
    __tablename__ = "render_jobs"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_render_job_idempotency"),
    )

    model_id: Mapped[UUID] = mapped_column(
        ForeignKey("model_assets.id", ondelete="CASCADE"), index=True, nullable=False
    )
    batch_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("render_batches.id", ondelete="CASCADE"), index=True, nullable=True
    )
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="queued", index=True)
    # Snapshot of the validated SceneConfig used for this job.
    config: Mapped[dict] = mapped_column(JsonType, nullable=False)
    angle_name: Mapped[str] = mapped_column(String(64), nullable=False, default="three-quarter")
    engine: Mapped[str] = mapped_column(String(16), nullable=False, default="eevee")
    preset_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    preset_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    # Measurable progress only (parsed from Blender output); null = unknown.
    progress: Mapped[float | None] = mapped_column(nullable=True)
    progress_detail: Mapped[str | None] = mapped_column(String(255), nullable=True)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    celery_task_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    blender_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    outputs = relationship(
        "RenderOutput", back_populates="job", cascade="all, delete-orphan"
    )


class RenderOutput(UuidPkMixin, TimestampMixin, Base):
    __tablename__ = "render_outputs"

    job_id: Mapped[UUID] = mapped_column(
        ForeignKey("render_jobs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    angle_name: Mapped[str] = mapped_column(String(64), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    format: Mapped[str] = mapped_column(String(8), nullable=False, default="png")
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(255), nullable=False)

    job = relationship("RenderJob", back_populates="outputs")


class RenderBatch(UuidPkMixin, TimestampMixin, Base):
    """Parent of per-angle render jobs sharing one config snapshot (Stage 5).

    Every child job uses the identical `config` (same preset version,
    lighting, background, output) — only the camera angle differs.
    """

    __tablename__ = "render_batches"

    model_id: Mapped[UUID] = mapped_column(
        ForeignKey("model_assets.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="queued", index=True)
    preset_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    preset_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    config: Mapped[dict] = mapped_column(JsonType, nullable=False)
    total_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    jobs = relationship("RenderJob", cascade="all, delete-orphan", order_by="RenderJob.created_at")


__all__ = ["RenderBatch", "RenderJob", "RenderOutput", "JOB_STATUSES"]
