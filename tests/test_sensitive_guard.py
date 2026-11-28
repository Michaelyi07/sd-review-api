"""AC3: sensitive demand types forced to staff_only; only ops_director may change."""
from tests.conftest import make_item

HEADERS_MEMBER = {"x-actor-id": "mgr-demo-0001", "x-actor-role": "member_manager"}
HEADERS_DIRECTOR = {"x-actor-id": "dir-demo-0001", "x-actor-role": "ops_director"}


def test_sensitive_forced_staff_only_regardless_of_request(client, session):
    item = make_item(session, demand_type="融资")
    r = client.post(
        f"/api/sd/items/{item.id}/review", headers=HEADERS_MEMBER,
        json={"action": "approve", "fields": dict(item.ai_extract), "visibility": "staff_only"},
    )
    assert r.status_code == 200
    assert r.json()["visibility"] == "staff_only"
    session.expire_all()
    session.refresh(item)
    assert item.visibility == "staff_only"


def test_member_manager_cannot_widen_sensitive_to_all_members(client, session):
    item = make_item(session, demand_type="并购")
    r = client.post(
        f"/api/sd/items/{item.id}/review", headers=HEADERS_MEMBER,
        json={"action": "approve", "fields": dict(item.ai_extract), "visibility": "all_members"},
    )
    assert r.status_code == 403, "member_manager widening a sensitive item must be rejected"
    session.expire_all()
    session.refresh(item)
    assert item.visibility == "staff_only"
    assert item.status == "pending_review", "403 must not change state"


def test_ops_director_may_change_sensitive_visibility(client, session):
    item = make_item(session, demand_type="人事")
    r = client.post(
        f"/api/sd/items/{item.id}/review", headers=HEADERS_DIRECTOR,
        json={"action": "approve", "fields": dict(item.ai_extract), "visibility": "all_members"},
    )
    assert r.status_code == 200
    assert r.json()["visibility"] == "all_members"
    session.expire_all()
    session.refresh(item)
    assert item.visibility == "all_members"


def test_all_three_sensitive_types_guarded(client, session):
    """订单敏感类三常量逐字：融资 / 并购 / 人事"""
    from sd_review.constants import SENSITIVE_TYPES

    assert SENSITIVE_TYPES == ["融资", "并购", "人事"]
    for demand_type in SENSITIVE_TYPES:
        item = make_item(session, demand_type=demand_type)
        r = client.post(
            f"/api/sd/items/{item.id}/review", headers=HEADERS_MEMBER,
            json={"action": "approve", "fields": dict(item.ai_extract),
                  "visibility": "all_members"},
        )
        assert r.status_code == 403, demand_type


def test_non_sensitive_type_allows_normal_visibility(client, session):
    item = make_item(session, demand_type="采购")
    r = client.post(
        f"/api/sd/items/{item.id}/review", headers=HEADERS_MEMBER,
        json={"action": "approve", "fields": dict(item.ai_extract), "visibility": "all_members"},
    )
    assert r.status_code == 200
    assert r.json()["visibility"] == "all_members"


def test_sensitive_bypass_via_field_edit_blocked(client, session):
    """审查修复回归：非敏感旧类型 + fields 改成敏感类型 + all_members → 按最终类型拦截。"""
    item = make_item(session, demand_type="采购")  # 旧类型非敏感
    fields = dict(item.ai_extract)
    fields["demand_type"] = "融资"  # 改成敏感类型
    r = client.post(
        f"/api/sd/items/{item.id}/review", headers=HEADERS_MEMBER,
        json={"action": "approve", "fields": fields, "visibility": "all_members"},
    )
    assert r.status_code == 403, "final demand_type is sensitive -> guard applies"
    session.expire_all()
    session.refresh(item)
    assert item.status == "pending_review"
    assert item.visibility == "staff_only"
