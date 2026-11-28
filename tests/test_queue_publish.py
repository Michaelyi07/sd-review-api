"""Queue listing, publish gate, and convention columns."""
import uuid

from sqlalchemy import text as sqltext

from tests.conftest import make_item


def test_review_queue_lists_pending_with_ai_extract(client, session):
    item = make_item(session, demand_type="融资", sensitive=True)
    r = client.get("/api/sd/review-queue")
    assert r.status_code == 200
    entries = [e for e in r.json()["items"] if e["id"] == str(item.id)]
    assert len(entries) == 1
    entry = entries[0]
    assert entry["ai_extract"], "queue carries AI-extracted fields"
    assert entry["candidate_duplicates"], "queue carries candidate duplicates"
    assert entry["submitted_at"] and entry["review_deadline"], "queue carries submitted time and deadline"


def test_queue_sorted_by_submitted_time(client, session):
    first = make_item(session, title="先提交的条目")
    second = make_item(session, title="后提交的条目")
    r = client.get("/api/sd/review-queue")
    ids = [e["id"] for e in r.json()["items"]]
    assert ids.index(str(first.id)) < ids.index(str(second.id))


def test_ai_extract_not_public_before_approve(client, session):
    """AI 抽取结果在复核通过前不得发布或对外展示。"""
    item = make_item(session)
    r = client.get(f"/api/sd/items/{item.id}")
    assert r.status_code == 404, "pending_review item is not public"

    # approve then check public view
    client.post(f"/api/sd/items/{item.id}/review",
                json={"action": "approve", "fields": dict(item.ai_extract)})
    # staff_only 条目：member 角色被拒（可见范围过滤），staff 可见
    r_member = client.get(f"/api/sd/items/{item.id}",
                          headers={"x-actor-id": "mem-demo-1", "x-actor-role": "member"})
    assert r_member.status_code == 403, "staff_only item hidden from members"
    r_staff = client.get(f"/api/sd/items/{item.id}",
                         headers={"x-actor-id": "mgr-demo-1", "x-actor-role": "member_manager"})
    assert r_staff.status_code == 200
    body = r_staff.json()
    assert "ai_extract" not in body, "published public view must not expose ai_extract"
    assert body["status"] == "published"


def test_approve_sets_published_and_valid_until_60d(client, session):
    item = make_item(session)
    r = client.post(f"/api/sd/items/{item.id}/review",
                    json={"action": "approve", "fields": dict(item.ai_extract)})
    body = r.json()
    assert body["status"] == "published"
    from datetime import datetime

    published = datetime.fromisoformat(body["published_at"])
    valid_until = datetime.fromisoformat(body["valid_until"])
    delta = (valid_until - published).total_seconds()
    assert 59.9 * 86400 <= delta <= 60.1 * 86400, "valid_until = published_at + 60 days"


def test_approve_validates_dictionary_values(client, session):
    item = make_item(session)
    fields = dict(item.ai_extract)
    fields["demand_type"] = "期货"  # not in dictionary
    r = client.post(f"/api/sd/items/{item.id}/review",
                    json={"action": "approve", "fields": fields})
    assert r.status_code == 422
    session.expire_all()
    session.refresh(item)
    assert item.status == "pending_review", "422 must not change state"


def test_convention_columns_on_sd_item(session):
    from sd_review.models import SdItem

    item = make_item(session)
    for col in ("id", "org_id", "site_id", "created_at", "created_by", "updated_at", "deleted_at"):
        assert hasattr(item, col), f"sd_item missing convention column {col}"
    with session.connection() as conn:
        id_type = conn.execute(sqltext(
            "SELECT data_type FROM information_schema.columns "
            "WHERE table_name='sd_item' AND column_name='id'"
        )).scalar()
        assert id_type == "uuid"
