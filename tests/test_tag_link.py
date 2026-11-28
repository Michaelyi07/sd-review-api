"""AC1: tag_link records appear ONLY after approve; source ai/human split."""
from tests.conftest import make_item


def test_taglink_count_zero_before_approve(client, session):
    item = make_item(session)
    # request_changes: no tag_link write
    r = client.post(
        f"/api/sd/items/{item.id}/review",
        json={"action": "request_changes", "reason": "请补充数量"},
    )
    assert r.status_code == 200
    from sd_review import stubs

    assert len(stubs.TAG_LINK_RECORDS) == 0, "request_changes must not write tag_link"


def test_approve_writes_taglink_with_source_and_confidence(client, session):
    item = make_item(session)
    r = client.post(
        f"/api/sd/items/{item.id}/review",
        json={"action": "approve", "fields": dict(item.ai_extract), "reason": "信息完整"},
    )
    assert r.status_code == 200
    from sd_review import stubs

    assert len(stubs.TAG_LINK_RECORDS) == len(item.ai_extract) - 1  # _confidence is metadata, skipped (value None)
    for rec in stubs.TAG_LINK_RECORDS:
        assert rec["source"] == "ai"  # untouched fields keep AI source
        assert rec["review_status"] == "confirmed"
        assert 0 <= rec["confidence"] <= 1
        assert rec["evidence_span"]


def test_reviewer_edited_field_gets_human_source(client, session):
    item = make_item(session)
    fields = dict(item.ai_extract)
    fields["quantity"] = "12 间"  # reviewer edits one field
    r = client.post(
        f"/api/sd/items/{item.id}/review",
        json={"action": "approve", "fields": fields},
    )
    assert r.status_code == 200
    from sd_review import stubs

    by_field = {rec["field"]: rec for rec in stubs.TAG_LINK_RECORDS}
    assert by_field["quantity"]["source"] == "human"
    assert by_field["quantity"]["confidence"] == 1.0
    assert by_field["title"]["source"] == "ai"
    assert by_field["title"]["review_status"] == "confirmed"


def test_reject_writes_no_taglink(client, session):
    item = make_item(session)
    r = client.post(
        f"/api/sd/items/{item.id}/review",
        json={"action": "reject", "reason": "与现有条目重复"},
    )
    assert r.status_code == 200
    from sd_review import stubs

    assert len(stubs.TAG_LINK_RECORDS) == 0, "reject must not write tag_link"
