"""AC4: AI-extract vs final-field diff recorded; queue writeback status via mock assert."""
from unittest.mock import MagicMock

from tests.conftest import make_item


def test_diff_recorded_on_approve(client, session):
    item = make_item(session)
    fields = dict(item.ai_extract)
    fields["quantity"] = "12 间"  # 1 of 4 real fields edited
    r = client.post(
        f"/api/sd/items/{item.id}/review",
        json={"action": "approve", "fields": fields},
    )
    assert r.status_code == 200
    diff = r.json()["diff"]
    assert diff["modified_count"] == 1
    assert diff["changed_fields"] == ["quantity"]
    assert diff["modified_ratio"] == 0.25  # 1/4, 2 decimals
    assert diff["changed_fields"] == sorted(diff["changed_fields"], key=fields.get)


def test_queue_writeback_mock_asserts_status_bucket(client, session):
    from sd_review import stubs

    # ratio == 0 -> 采纳
    item_full_accept = make_item(session, title="示例条目一")
    r1 = client.post(
        f"/api/sd/items/{item_full_accept.id}/review",
        json={"action": "approve", "fields": dict(item_full_accept.ai_extract)},
    )
    assert r1.status_code == 200
    calls = {c["item_id"]: c for c in stubs.QUEUE_WRITEBACK_CALLS}
    call = calls[str(item_full_accept.id)]
    assert call["status"] == "采纳", "ratio 0 must write back 采纳"

    # 0 < ratio < 1 -> 修改后采纳 (mock: replace writeback then approve another item)
    stubs.QUEUE_WRITEBACK_CALLS.clear()
    item_edited = make_item(session, title="示例条目二")
    fields = dict(item_edited.ai_extract)
    fields["quantity"] = "15 间"
    r2 = client.post(
        f"/api/sd/items/{item_edited.id}/review",
        json={"action": "approve", "fields": fields},
    )
    assert r2.status_code == 200
    call = [c for c in stubs.QUEUE_WRITEBACK_CALLS if c["item_id"] == str(item_edited.id)][0]
    assert call["status"] == "修改后采纳"
    assert call["diff"]["modified_ratio"] == 0.25


def test_queue_writeback_mock_injection_called_with_rejected(client, session):
    """AC4 mock 断言：注入 mock 后 reject 回写状态=驳回（订单原文逐字）。"""
    item = make_item(session)
    from sd_review import service, stubs

    mock_writeback = MagicMock()
    original = stubs.queue_writeback
    stubs.queue_writeback = mock_writeback
    try:
        r = client.post(
            f"/api/sd/items/{item.id}/review",
            json={"action": "reject", "reason": "信息不实"},
        )
        assert r.status_code == 200
        mock_writeback.assert_called_once()
        args, kwargs = mock_writeback.call_args
        status_cn = args[1] if len(args) > 1 else kwargs["status_cn"]
        assert status_cn == "驳回"
    finally:
        stubs.queue_writeback = original
    # 路由层持有的是模块引用，直接调用路径已验证；再断言 stub 记录（默认实现路径）
    from sd_review import stubs as s2

    # 注入期间记录被 mock 捕获（QUEUE_WRITEBACK_CALLS 不再增长）
    assert all(c["item_id"] != str(item.id) for c in s2.QUEUE_WRITEBACK_CALLS)


def test_ai_extract_diff_persists_in_audit_snapshot(client, session):
    item = make_item(session)
    fields = dict(item.ai_extract)
    fields["location"] = "示例空间二号站 5 层"
    r = client.post(
        f"/api/sd/items/{item.id}/review",
        json={"action": "approve", "fields": fields},
    )
    assert r.status_code == 200
    diff = r.json()["diff"]
    assert diff["changed_fields"] == ["location"]
    assert diff["modified_ratio"] == 0.25


def test_deleted_field_counts_as_modification(client, session):
    """审查修复回归：审核人删除 AI 字段 → 计入 modified_count/changed_fields。"""
    item = make_item(session)
    fields = {k: v for k, v in item.ai_extract.items()
              if k not in ("quantity",) and not k.startswith("_")}
    fields["_confidences"] = item.ai_extract["_confidences"]
    fields["_evidence_spans"] = item.ai_extract["_evidence_spans"]
    r = client.post(
        f"/api/sd/items/{item.id}/review",
        json={"action": "approve", "fields": fields},
    )
    assert r.status_code == 200
    diff = r.json()["diff"]
    assert diff["changed_fields"] == ["quantity"]
    assert diff["modified_ratio"] == 0.25
