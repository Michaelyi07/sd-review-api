"""add ai_meta column (extraction metadata separated from data keys)

Revision ID: 0002_sd_item_ai_meta
Revises: 0001_sd_review
Create Date: 2026-11-29
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0002_sd_item_ai_meta"
down_revision = "0001_sd_review"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("sd_item", sa.Column("ai_meta", JSONB, nullable=False,
                                       server_default=sa.text("'{}'::jsonb")))


def downgrade() -> None:
    op.drop_column("sd_item", "ai_meta")
