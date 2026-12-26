"""Create ai_backgrounds table (Stage 6).

Revision ID: 0007
Revises: 0006
Create Date: Stage 6
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ai_backgrounds",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("model_id", sa.Uuid(), nullable=True),
        sa.Column("prompt", sa.String(length=500), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False, server_default="disabled"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="queued"),
        sa.Column("storage_key", sa.String(length=255), nullable=True),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("cancel_requested", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("error_message", sa.String(length=2000), nullable=True),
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
        sa.ForeignKeyConstraint(["model_id"], ["model_assets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_ai_backgrounds_user_id"), "ai_backgrounds", ["user_id"], unique=False)
    op.create_index(
        op.f("ix_ai_backgrounds_model_id"), "ai_backgrounds", ["model_id"], unique=False
    )
    op.create_index(op.f("ix_ai_backgrounds_status"), "ai_backgrounds", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_ai_backgrounds_status"), table_name="ai_backgrounds")
    op.drop_index(op.f("ix_ai_backgrounds_model_id"), table_name="ai_backgrounds")
    op.drop_index(op.f("ix_ai_backgrounds_user_id"), table_name="ai_backgrounds")
    op.drop_table("ai_backgrounds")
