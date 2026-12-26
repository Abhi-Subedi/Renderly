"""User-saved rendering presets (v0 Module H)."""

from uuid import UUID

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UuidPkMixin
from app.models.model_asset import JsonType


class UserPreset(UuidPkMixin, TimestampMixin, Base):
    __tablename__ = "user_presets"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    config: Mapped[dict] = mapped_column(JsonType, nullable=False)
