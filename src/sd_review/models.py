"""ORM models (SQLAlchemy 2 style) — unified convention columns on both tables."""
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base, new_uuid


class OrgSiteMixin:
    org_id: Mapped[str] = mapped_column(String(64), nullable=False, default="org-demo-0000")
    site_id: Mapped[str] = mapped_column(String(64), nullable=False, default="site-demo-0001")


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, default="system")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SdItem(TimestampMixin, OrgSiteMixin, Base):
    """供需条目：AI 抽取 → 人工审核 → 发布。统一 7 个约定列。"""

    __tablename__ = "sd_item"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    demand_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft")
    visibility: Mapped[str] = mapped_column(String(32), nullable=False, default="staff_only")
    ai_extract: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    ai_meta: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    final_fields: Mapped[dict] = mapped_column(JSONB, nullable=True)
    candidate_duplicates: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    publisher_id: Mapped[str] = mapped_column(String(64), nullable=False, default="pub-demo-0001")


class AuditLog(TimestampMixin, OrgSiteMixin, Base):
    """审核动作审计日志（每个审核动作恰好一条）。"""

    __tablename__ = "audit_log"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=new_uuid)
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    actor: Mapped[str] = mapped_column(String(64), nullable=False)
    before_status: Mapped[str] = mapped_column(String(32), nullable=False)
    after_status: Mapped[str] = mapped_column(String(32), nullable=False)
    reason_digest: Mapped[str] = mapped_column(Text, nullable=False, default="")
    reason_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    diff_snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
