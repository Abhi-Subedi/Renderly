"""v0: ai_backgrounds.kind + user_presets table.

Revision ID: 0009
Revises: 0008
Create Date: v0
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "ai_backgrounds",
        sa.Column("kind", sa.String(length=16), server_default="backdrop", nullable=False),
    )
    op.create_table(
        "user_presets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_user_presets_user_id"), "user_presets", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_user_presets_user_id"), table_name="user_presets")
    op.drop_table("user_presets")
    op.drop_column("ai_backgrounds", "kind")
