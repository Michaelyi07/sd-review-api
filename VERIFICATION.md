# VERIFICATION — sd-review API

Environment (evidence/env_versions.txt, recorded 2026-11-29): Python 3.13.14
(`sys.version`, satisfies the ticket's Python 3.11+ constraint) on Windows;
PostgreSQL 16.9 at loopback port 5433; fastapi 0.165.0 / sqlalchemy 2.1.8 /
alembic 1.20.1 / psycopg2-binary 2.9.13 / pydantic 2.14.4 / pytest 9.2.0.

## Command and raw output

```bash
python -m pytest tests/ -v
```

Raw tail (full log: evidence/pytest_full_output.txt):

```
============================= 32 passed in 17.79s =============================
```

The suite runs against a real PostgreSQL 16 instance: conftest creates the test
database, drops/recreates the public schema and executes `alembic upgrade head`
in-process — the migration file is the only schema source (no `create_all`, no
SQLite anywhere).

Critic round-1 fixes (commit set after da6fb87): extraction metadata moved out
of ai_extract into a dedicated ai_meta JSONB column (migration 0002, no magic
keys inside data); docker-compose.yml added for offline PostgreSQL 16 runs.

Independent-review fixes (round 1, all landed in commit da6fb87):
requirements.txt added; sensitive guard now evaluates the FINAL demand_type
(bypass via field edit blocked, regression test added); tag_link confidence and
evidence spans come from the AI-extraction metadata (_confidences/_evidence_spans,
never fabricated, missing metadata raises); public item endpoint enforces
visibility (staff_only requires a staff role, member -> 403); request_changes
comment required (422); deleted fields count as modifications in the diff;
audit rows carry reason_text alongside the digest; stub/migration residue from
another ticket removed.

## Acceptance criteria mapping

| AC (ticket) | Tests |
|---|---|
| 1. approve 之后才出现 tag_link 记录（测试） | `tests/test_tag_link.py::test_taglink_count_zero_before_approve`（request_changes 后计数=0）、`::test_approve_writes_taglink_with_source_and_confidence`（source/confidence/review_status=confirmed）、`::test_reviewer_edited_field_gets_human_source`、`::test_reject_writes_no_taglink` |
| 2. reject 未填原因返回 422（测试） | `tests/test_reject_reason.py::test_reject_missing_reason_422`、`::test_reject_blank_reason_422`（空白三种）、`::test_reject_reason_422_leaves_status_unchanged`、`::test_reject_with_reason_succeeds_and_notifies` |
| 3. 敏感需求类型被强制为 staff_only，会员经理无法改为全体可见（测试） | `tests/test_sensitive_guard.py::test_sensitive_forced_staff_only_regardless_of_request`、`::test_member_manager_cannot_widen_sensitive_to_all_members`（403 且状态不变）、`::test_ops_director_may_change_sensitive_visibility`、`::test_all_three_sensitive_types_guarded`（融资/并购/人事三常量逐字） |
| 4. AI 结果与最终字段的差异被记录并回写复核队列桩（mock 断言） | `tests/test_diff_writeback.py::test_diff_recorded_on_approve`（ratio 2 位小数）、`::test_queue_writeback_mock_asserts_status_bucket`（采纳/修改后采纳）、`::test_queue_writeback_mock_injection_called_with_rejected`（MagicMock 注入断言 驳回） |
| 5. 每个审核动作写一条审计记录（桩断言） | `tests/test_audit.py::test_each_action_writes_one_audit_row`（真表逐动作 +1）、`::test_validation_422_writes_no_audit_row`、`::test_audit_writer_mock_asserts_call_count`（MagicMock call_count=1）、`::test_audit_row_has_unified_convention_columns` |

## Mutation experiments (implementation mutated -> test red -> reverted)

| Mutation | Test that went red |
|---|---|
| Removed the sensitive-type visibility guard | `tests/test_sensitive_guard.py::test_member_manager_cannot_widen_sensitive_to_all_members` |
| Removed the reject-reason requirement | `tests/test_reject_reason.py::test_reject_missing_reason_422` |
| Wrote tag_link on reject as well (broke approve-only) | `tests/test_tag_link.py::test_reject_writes_no_taglink` |
| Sensitive guard reverted to the stale demand_type (bypass via fields) | `tests/test_sensitive_guard.py::test_sensitive_bypass_via_field_edit_blocked` |
| Diff ignored deleted fields | `tests/test_diff_writeback.py::test_deleted_field_counts_as_modification` |
| Removed the public-endpoint visibility filter | `tests/test_queue_publish.py::test_ai_extract_not_public_before_approve` |

Each mutation was applied, the targeted test failed, then the change was
reverted and the full suite re-run green (32 passed).
