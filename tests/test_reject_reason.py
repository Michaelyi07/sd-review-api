"""AC2: reject without reason returns 422 before any state change."""
from tests.conftest import make_item


def _reject(client, item, reason=None):
    body = {"action": "reject"}
    if reason is not None:
        body["reason"] = reason
    return client.post(f"/api/sd/items/{item.id}/review", json=body)


def test_reject_missing_reason_422(client, session):
    item = make_item(session)
    r = _reject(client, item)
    assert r.status_code == 422
    assert r.json()["detail"]


def test_reject_blank_reason_422(client, session):
    item = make_item(session)
    for blank in ("", "   ", "\t\n"):
        r = _reject(client, item, reason=blank)
        assert r.status_code == 422, f"whitespace reason {blank!r} counts as missing"


def test_reject_reason_422_leaves_status_unchanged(client, session):
    item = make_item(session)
    r = _reject(client, item)
    assert r.status_code == 422
    session.expire_all()
    session.refresh(item)
    assert item.status == "pending_review", "422 must not change item state"


def test_reject_with_reason_succeeds_and_notifies(client, session):
    item = make_item(session)
    r = client.post(
        f"/api/sd/items/{item.id}/review",
        json={"action": "reject", "reason": "与现有条目重复"},
    )
    assert r.status_code == 200
    assert r.json()["status"] == "draft"
    from sd_review import stubs

    assert stubs.NOTIFICATIONS, "reject notifies the publisher (stub)"
    assert stubs.NOTIFICATIONS[0]["publisher_id"] == item.publisher_id
    assert "驳回" in stubs.NOTIFICATIONS[0]["message"]
    session.expire_all()
    session.refresh(item)
    assert item.status == "draft"


def test_request_changes_returns_with_comment(client, session):
    item = make_item(session)
    r = client.post(
        f"/api/sd/items/{item.id}/review",
        json={"action": "request_changes", "reason": "请补充交付周期"},
    )
    assert r.status_code == 200
    assert r.json()["status"] == "changes_requested"
    session.expire_all()
    session.refresh(item)
    assert item.status == "changes_requested"


def test_request_changes_without_comment_422(client, session):
    """订单原文「request_changes 退回并附修改意见」——意见必填。"""
    item = make_item(session)
    r = client.post(f"/api/sd/items/{item.id}/review", json={"action": "request_changes"})
    assert r.status_code == 422
    session.expire_all()
    session.refresh(item)
    assert item.status == "pending_review"
