"""Add scene_config + prepared_scene JSON columns to model_assets.

Revision ID: 0004
Revises: 0003
Create Date: Stage 3
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("model_assets", sa.Column("scene_config", sa.JSON(), nullable=True))
    op.add_column("model_assets", sa.Column("prepared_scene", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("model_assets", "prepared_scene")
    op.drop_column("model_assets", "scene_config")
