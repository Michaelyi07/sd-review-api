"""Interface stubs (S2-TAX / notification / review-queue writeback) — injectable
so tests can mock-assert calls (AC4/AC5). Real integration points listed in README."""
from __future__ import annotations

import uuid

# S2-TAX stub: tag_link records created ONLY inside the approve transaction.
# Records: {item_id, field, value, source(ai|human), confidence, evidence_span, review_status}
TAG_LINK_RECORDS: list[dict] = []


def reset_stubs() -> None:
    TAG_LINK_RECORDS.clear()
    NOTIFICATIONS.clear()


def s2_tax_write_tag_link(
    item_id: uuid.UUID,
    field: str,
    value: str,
    *,
    source: str,
    confidence: float,
    evidence_span: str,
    review_status: str = "confirmed",
) -> dict:
    """S2-TAX 接口桩：写入 tag_link（source 区分 ai / human，带置信度、依据片段）。"""
    record = {
        "item_id": str(item_id),
        "field": field,
        "value": value,
        "source": source,
        "confidence": confidence,
        "evidence_span": evidence_span,
        "review_status": review_status,
    }
    TAG_LINK_RECORDS.append(record)
    return record


# notification stub (通知接口桩): reject 时通知发布人
NOTIFICATIONS: list[dict] = []


def notify_publisher(item_id: uuid.UUID, publisher_id: str, message: str) -> dict:
    notification = {"item_id": str(item_id), "publisher_id": publisher_id, "message": message}
    NOTIFICATIONS.append(notification)
    return notification


# review-queue writeback stub (复核队列桩): 回写条目状态（采纳/修改后采纳/驳回）
QUEUE_WRITEBACK_CALLS: list[dict] = []


def queue_writeback(item_id: uuid.UUID, status_cn: str, diff: dict) -> dict:
    call = {"item_id": str(item_id), "status": status_cn, "diff": diff}
    QUEUE_WRITEBACK_CALLS.append(call)
    return call


def reset_all() -> None:
    TAG_LINK_RECORDS.clear()
    NOTIFICATIONS.clear()
    QUEUE_WRITEBACK_CALLS.clear()
