"""Create model_assets table (uploaded GLB/GLTF files + metadata).

Revision ID: 0003
Revises: 0002
Create Date: Stage 2
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "model_assets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("format", sa.String(length=8), nullable=False),
        sa.Column("content_type", sa.String(length=120), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("storage_key", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="processing"),
        sa.Column("mesh_count", sa.Integer(), nullable=True),
        sa.Column("primitive_count", sa.Integer(), nullable=True),
        sa.Column("material_count", sa.Integer(), nullable=True),
        sa.Column("texture_count", sa.Integer(), nullable=True),
        sa.Column("node_count", sa.Integer(), nullable=True),
        # Portable JSON (JSONB on Postgres via the ORM type variant).
        sa.Column("bounding_box_min", sa.JSON(), nullable=True),
        sa.Column("bounding_box_max", sa.JSON(), nullable=True),
        sa.Column("dimensions", sa.JSON(), nullable=True),
        sa.Column("error_message", sa.String(length=1000), nullable=True),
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
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_model_assets_project_id"), "model_assets", ["project_id"], unique=False
    )
    op.create_index(op.f("ix_model_assets_user_id"), "model_assets", ["user_id"], unique=False)
    op.create_index(op.f("ix_model_assets_status"), "model_assets", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_model_assets_status"), table_name="model_assets")
    op.drop_index(op.f("ix_model_assets_user_id"), table_name="model_assets")
    op.drop_index(op.f("ix_model_assets_project_id"), table_name="model_assets")
    op.drop_table("model_assets")
