"""User model.

Stage 1 foundation only: real authentication arrives in Stage 7
(ADR-0003), but every future ownership relationship references this
table via `user_id` from day one — that design decision is made now,
the sign-in UI/flow is not.
"""

from sqlalchemy import Boolean, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UuidPkMixin


class User(UuidPkMixin, TimestampMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(320), unique=True, index=True, nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    projects = relationship(
        "Project", back_populates="owner", cascade="all, delete-orphan"
    )
