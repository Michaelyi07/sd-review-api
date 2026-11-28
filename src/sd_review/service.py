"""Review service: state machine, sensitive-type guard, diff computation, audit.

All injected writers (audit / queue writeback) default to the stub-backed
implementations and are replaceable, so tests can mock-assert call counts.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import stubs
from .constants import (
    DEMAND_TYPE_DICTIONARY,
    DIFF_RATIO_DECIMALS,
    QUEUE_STATUS_ACCEPTED,
    QUEUE_STATUS_ACCEPTED_WITH_EDITS,
    QUEUE_STATUS_REJECTED,
    SENSITIVE_TYPES,
    VALID_UNTIL_DAYS,
    VISIBILITY_DICTIONARY,
)
from .models import AuditLog, SdItem

ROLES_ALLOWED_VISIBILITY_CHANGE = ("ops_director",)  # 仅运营主管可改


def is_sensitive(demand_type: str) -> bool:
    return demand_type in SENSITIVE_TYPES


def compute_diff(ai_extract: dict, final_fields: dict) -> dict:
    """AI 抽取结果 vs 最终字段差异：修改字段数、修改比例（2 位小数）、修改字段清单（按 AI 抽取键的工单顺序）。
    `_` 前缀键（如 _confidence）是元数据，不参与 diff。"""
    real_keys = [k for k in ai_extract if not k.startswith("_")]
    changed = [
        k for k in real_keys
        if k not in final_fields or final_fields[k] != ai_extract[k]
    ]
    modified_count = len(changed)
    total = len(real_keys)
    ratio = round(modified_count / total, DIFF_RATIO_DECIMALS) if total else 0.0
    return {
        "modified_count": modified_count,
        "modified_ratio": ratio,
        "changed_fields": changed,
    }


def queue_status_for(action: str, ratio: float) -> str:
    """回写复核队列的状态常量（订单原文逐字）：采纳 / 修改后采纳 / 驳回。"""
    if action == "reject":
        return QUEUE_STATUS_REJECTED
    if ratio == 0:
        return QUEUE_STATUS_ACCEPTED
    return QUEUE_STATUS_ACCEPTED_WITH_EDITS


def make_audit_writer(session: Session):
    """默认审计写入：写 audit_log 表。测试可替换为 mock。"""

    def _write(
        *,
        action: str,
        item_id: uuid.UUID,
        actor: str,
        before_status: str,
        after_status: str,
        reason: str | None,
        diff: dict | None = None,
        org_id: str = "org-demo-0000",
        site_id: str = "site-demo-0001",
    ) -> None:
        digest = hashlib.sha256((reason or "").encode("utf-8")).hexdigest()[:16]
        session.add(
            AuditLog(
                id=uuid.uuid4(),
                action=action,
                item_id=item_id,
                actor=actor,
                before_status=before_status,
                after_status=after_status,
                reason_text=reason or "",
                reason_digest=digest,
                diff_snapshot=diff or {},
                created_by=actor,
                org_id=org_id,
                site_id=site_id,
            )
        )
        session.commit()

    return _write


def review_item(
    session: Session,
    *,
    item: SdItem,
    action: str,
    actor: str,
    role: str,
    fields: dict | None = None,
    visibility: str | None = None,
    reason: str | None = None,
    audit_writer=None,
) -> tuple[dict | None, int]:
    """审核状态机。返回 (响应体, HTTP 状态码)。校验失败返回 (None, 422)；权限不足 (None, 403)。"""
    if audit_writer is None:
        audit_writer = make_audit_writer(session)
    before_status = item.status
    now = dt.datetime.now(dt.timezone.utc)

    # 字典值与可见范围校验（approve）——422 先于任何状态变更
    if action == "approve":
        if fields:
            dt_value = fields.get("demand_type")
            if dt_value is not None and dt_value not in DEMAND_TYPE_DICTIONARY:
                return None, 422
        if visibility is not None and visibility not in VISIBILITY_DICTIONARY:
            return None, 422

    final_fields = dict(fields) if fields is not None else dict(item.ai_extract)
    target_visibility = visibility or item.visibility

    # 敏感类守卫（服务层，非 UI）：按「最终 demand_type」判定（fields 可改类型，防绕过）
    effective_demand_type = final_fields.get("demand_type", item.demand_type)
    if is_sensitive(effective_demand_type):
        requested_change = visibility is not None and visibility != "staff_only"
        if requested_change and role not in ROLES_ALLOWED_VISIBILITY_CHANGE:
            return None, 403
        if requested_change and role in ROLES_ALLOWED_VISIBILITY_CHANGE:
            target_visibility = visibility  # 运营主管可改
        else:
            target_visibility = "staff_only"  # 强制 staff_only
    elif visibility is not None:
        target_visibility = visibility

    if action == "approve":
        diff = compute_diff(item.ai_extract, final_fields)
        # 元数据完整性校验先于任何状态变更（防「已发布却 422」）
        meta_conf = item.ai_extract.get("_confidences") or {}
        meta_evidence = item.ai_extract.get("_evidence_spans") or {}
        for key in item.ai_extract:
            if key.startswith("_") or final_fields.get(key) is None:
                continue
            if key not in meta_conf or key not in meta_evidence:
                raise ValueError(f"ai_extract field {key!r} lacks _confidences/_evidence_spans metadata")
        item.final_fields = final_fields
        item.status = "published"
        item.visibility = target_visibility
        item.published_at = now
        item.valid_until = now + dt.timedelta(days=VALID_UNTIL_DAYS)
        session.commit()

        # S2-TAX 写 tag_link（仅在 approve 之后）：未改字段 source=ai（AI 置信度+抽取依据片段），
        # 修改字段 source=human（置信度 1.0，依据=审核意见）
        for key in item.ai_extract:
            if key.startswith("_"):
                continue  # 元数据键不是抽取字段
            value = final_fields.get(key)
            if value is None:
                continue  # 删除型修改：字段被删除，无值可写 tag_link（diff 已记录）
            if key in diff["changed_fields"]:
                source, confidence, evidence_span = "human", 1.0, (reason or "reviewer edit")
            else:
                source, confidence, evidence_span = "ai", float(meta_conf[key]), str(meta_evidence[key])
            stubs.s2_tax_write_tag_link(
                item.id, key, str(value), source=source,
                confidence=confidence, evidence_span=evidence_span, review_status="confirmed",
            )
        # 回写复核队列（桩）
        stubs.queue_writeback(item.id, queue_status_for("approve", diff["modified_ratio"]), diff)
        audit_writer(
            action=action, item_id=item.id, actor=actor,
            before_status=before_status, after_status=item.status,
            reason=reason, diff=diff,
            org_id=item.org_id, site_id=item.site_id,
        )
        return {
            "id": str(item.id), "status": item.status,
            "published_at": item.published_at.isoformat(),
            "valid_until": item.valid_until.isoformat(),
            "visibility": item.visibility, "diff": diff,
        }, 200

    if action == "reject":
        item.status = "draft"
        item.visibility = target_visibility if not is_sensitive(item.demand_type) else "staff_only"
        session.commit()
        stubs.notify_publisher(item.id, item.publisher_id, f"条目已被驳回：{reason}")
        stubs.queue_writeback(item.id, queue_status_for("reject", 0.0),
                              {"modified_count": 0, "modified_ratio": 0.0, "changed_fields": []})
        audit_writer(
            action=action, item_id=item.id, actor=actor,
            before_status=before_status, after_status=item.status,
            reason=reason, diff=None,
            org_id=item.org_id, site_id=item.site_id,
        )
        return {"id": str(item.id), "status": item.status}, 200

    # request_changes：退回并附修改意见（不在订单三状态枚举内，不回写复核队列）
    item.status = "changes_requested"
    session.commit()
    audit_writer(
        action=action, item_id=item.id, actor=actor,
        before_status=before_status, after_status=item.status,
        reason=reason, diff=None,
        org_id=item.org_id, site_id=item.site_id,
    )
    return {"id": str(item.id), "status": item.status}, 200
