"""sd_item, audit_log

Revision ID: 0001_sd_review
Revises:
Create Date: 2026-11-29
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "0001_sd_review"
down_revision = None
branch_labels = None
depends_on = None

BUSINESS_COLUMNS = (
    sa.Column("org_id", sa.String(64), nullable=False, server_default="org-demo-0000"),
    sa.Column("site_id", sa.String(64), nullable=False, server_default="site-demo-0001"),
    sa.Column(
        "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    ),
    sa.Column("created_by", sa.String(64), nullable=False, server_default="system"),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
)


def upgrade() -> None:
    op.create_table(
        "sd_item",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("demand_type", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="draft"),
        sa.Column("visibility", sa.String(32), nullable=False, server_default="staff_only"),
        sa.Column("ai_extract", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("final_fields", JSONB, nullable=True),
        sa.Column("candidate_duplicates", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_deadline", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("publisher_id", sa.String(64), nullable=False, server_default="pub-demo-0001"),
        *BUSINESS_COLUMNS,
    )
    op.create_index("ix_sd_item_status", "sd_item", ["status"])

    op.create_table(
        "audit_log",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("item_id", UUID(as_uuid=True), nullable=False),
        sa.Column("actor", sa.String(64), nullable=False),
        sa.Column("before_status", sa.String(32), nullable=False),
        sa.Column("after_status", sa.String(32), nullable=False),
        sa.Column("reason_digest", sa.Text, nullable=False, server_default=""),
        sa.Column("reason_text", sa.Text, nullable=False, server_default=""),
        sa.Column("diff_snapshot", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        *BUSINESS_COLUMNS,
    )
    op.create_index("ix_audit_log_item_id", "audit_log", ["item_id"])


def downgrade() -> None:
    op.drop_index("ix_audit_log_item_id", table_name="audit_log")
    op.drop_table("audit_log")
    op.drop_index("ix_sd_item_status", table_name="sd_item")
    op.drop_table("sd_item")
