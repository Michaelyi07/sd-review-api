"""AC5: every review action writes exactly one audit row (mock assert + real table)."""
import hashlib
from unittest.mock import MagicMock

from sqlalchemy import select

from sd_review.models import AuditLog
from tests.conftest import make_item


def _audit_rows(session, item_id):
    return session.execute(
        select(AuditLog).where(AuditLog.item_id == item_id)
    ).scalars().all()


def test_each_action_writes_one_audit_row(client, session):
    item = make_item(session)
    client.post(f"/api/sd/items/{item.id}/review",
                json={"action": "request_changes", "reason": "请补充交付周期"})
    rows = _audit_rows(session, item.id)
    assert len(rows) == 1
    assert rows[0].action == "request_changes"

    client.post(f"/api/sd/items/{item.id}/review",
                json={"action": "approve", "fields": dict(item.ai_extract)})
    rows = _audit_rows(session, item.id)
    assert len(rows) == 2, "each review action appends exactly one audit row"
    assert rows[1].action == "approve"
    assert rows[1].before_status == "changes_requested"
    assert rows[1].after_status == "published"


def test_reject_audit_row_with_reason_digest(client, session):
    item = make_item(session)
    client.post(f"/api/sd/items/{item.id}/review",
                json={"action": "reject", "reason": "与现有条目重复"})
    rows = _audit_rows(session, item.id)
    assert len(rows) == 1
    expected = hashlib.sha256("与现有条目重复".encode("utf-8")).hexdigest()[:16]
    assert rows[0].reason_digest == expected
    assert rows[0].after_status == "draft"


def test_validation_422_writes_no_audit_row(client, session):
    item = make_item(session)
    r = client.post(f"/api/sd/items/{item.id}/review", json={"action": "reject"})
    assert r.status_code == 422
    assert _audit_rows(session, item.id) == [], "nothing happened -> no audit row"


def test_audit_writer_mock_asserts_call_count(client, session):
    """AC5 桩断言：注入 mock audit_writer，断言每次 POST 恰好调用一次。"""
    item = make_item(session)
    from sd_review import service

    mock_writer = MagicMock()
    original = service.make_audit_writer
    service.make_audit_writer = MagicMock(return_value=mock_writer)
    try:
        r = client.post(
            f"/api/sd/items/{item.id}/review",
            json={"action": "approve", "fields": dict(item.ai_extract)},
        )
        assert r.status_code == 200
        assert mock_writer.call_count == 1
        kwargs = mock_writer.call_args.kwargs
        assert kwargs["action"] == "approve"
        assert str(kwargs["item_id"]) == str(item.id)
        assert kwargs["actor"]
        assert kwargs["before_status"] == "pending_review"
        assert kwargs["after_status"] == "published"
    finally:
        service.make_audit_writer = original


def test_audit_row_has_unified_convention_columns(client, session):
    item = make_item(session)
    client.post(f"/api/sd/items/{item.id}/review",
                json={"action": "approve", "fields": dict(item.ai_extract)})
    rows = _audit_rows(session, item.id)
    row = rows[0]
    for col in ("org_id", "site_id", "created_at", "created_by", "updated_at", "deleted_at"):
        assert hasattr(row, col), f"audit_log missing convention column {col}"
