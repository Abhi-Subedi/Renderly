"""Create render_batches + jobs.batch_id (multi-angle batches, Stage 5).

Revision ID: 0006
Revises: 0005
Create Date: Stage 5
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "render_batches",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("model_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="queued"),
        sa.Column("preset_id", sa.String(length=64), nullable=True),
        sa.Column("preset_version", sa.String(length=32), nullable=True),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("total_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("completed_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("failed_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("error_message", sa.String(length=2000), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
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
    op.create_index(
        op.f("ix_render_batches_model_id"), "render_batches", ["model_id"], unique=False
    )
    op.create_index(op.f("ix_render_batches_user_id"), "render_batches", ["user_id"], unique=False)
    op.create_index(op.f("ix_render_batches_status"), "render_batches", ["status"], unique=False)
    # Batch mode: ADD CONSTRAINT is unsupported on SQLite outside batch mode.
    with op.batch_alter_table("render_jobs") as batch_op:
        batch_op.add_column(sa.Column("batch_id", sa.Uuid(), nullable=True))
        batch_op.create_foreign_key(
            "fk_render_jobs_batch_id", "render_batches", ["batch_id"], ["id"],
            ondelete="CASCADE",
        )
        batch_op.create_index(op.f("ix_render_jobs_batch_id"), ["batch_id"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("render_jobs") as batch_op:
        batch_op.drop_index(op.f("ix_render_jobs_batch_id"))
        batch_op.drop_constraint("fk_render_jobs_batch_id", type_="foreignkey")
        batch_op.drop_column("batch_id")
    op.drop_index(op.f("ix_render_batches_status"), table_name="render_batches")
    op.drop_index(op.f("ix_render_batches_user_id"), table_name="render_batches")
    op.drop_index(op.f("ix_render_batches_model_id"), table_name="render_batches")
    op.drop_table("render_batches")
