"""AI-generated background image (Stage 6, Part B).

A background is a backdrop composited *behind* the real rendered model —
the uploaded geometry/materials remain the only product source of truth.
Rows are owned by the requesting user and linked to the model they were
generated for (nullable).
"""

from uuid import UUID

from sqlalchemy import Boolean, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UuidPkMixin
from app.models.model_asset import JsonType


class AIBackground(UuidPkMixin, TimestampMixin, Base):
    __tablename__ = "ai_backgrounds"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    model_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("model_assets.id", ondelete="CASCADE"), index=True, nullable=True
    )
    prompt: Mapped[str] = mapped_column(String(500), nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="disabled")
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="backdrop")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued", index=True)
    storage_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    error_message: Mapped[str | None] = mapped_column(String(2000), nullable=True)


class AISceneProposal(UuidPkMixin, TimestampMixin, Base):
    """Persisted AI assistant proposal (Stage 7 history)."""

    __tablename__ = "ai_scene_proposals"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    model_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("model_assets.id", ondelete="CASCADE"), index=True, nullable=True
    )
    prompt: Mapped[str] = mapped_column(String(500), nullable=False)
    summary: Mapped[str] = mapped_column(String(1000), nullable=False, default="")
    config: Mapped[dict] = mapped_column(JsonType, nullable=False)
    changes: Mapped[list] = mapped_column(JsonType, nullable=False, default=list)
