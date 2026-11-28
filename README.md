# sd-review — Supply-demand review & publish API (tag_link only after approval)

Delivery repository: https://github.com/Michaelyi07/sd-review-api (public, anonymously retrievable).

FastAPI + SQLAlchemy 2 + Alembic + PostgreSQL 16 backend for the member space
platform's supply-demand hall: AI-extracted entries go through a human review
gate before anything is published.

## Behaviour

- `GET /api/sd/review-queue` — pending_review entries with AI-extracted fields,
  candidate duplicates, submitted time and review deadline (staff-only).
- `POST /api/sd/items/{id}/review` `{action, fields, visibility, reason}`:
  - `approve`: validates dictionary values (demand_type / visibility), sets
    status=published, writes `published_at` and `valid_until` (= +60 days),
    writes tag_link records via the S2-TAX stub only on approve, after the item
    row commit (untouched fields `source=ai` with AI confidence, reviewer-edited
    fields `source=human` confidence 1.0, `review_status=confirmed`).
  - `reject`: reason required (missing/blank → 422 before any state change),
    returns the item to draft, notifies the publisher (stub).
  - `request_changes`: returns the item with the comment attached.
- Diff between AI extraction and final fields: `modified_count`,
  `modified_ratio` (2 decimals), `changed_fields` — written back to the
  review-queue stub with the ticket's three Chinese status constants:
  ratio 0 → 采纳, 0 < ratio < 1 → 修改后采纳, reject → 驳回.
- Sensitive demand types (融资 / 并购 / 人事 — ticket literals) force
  `staff_only`; widening by anyone other than ops_director → 403 with no state
  change.
- Every review action writes exactly one audit row (audit_log table, injectable
  writer for mock asserts); a 422 validation failure writes none.
- AI extraction results are never published or exposed before approval: the
  public item view returns 404 until published and never contains `ai_extract`.

## Layout

```
src/sd_review/
  api.py          build_app factory: queue GET / review POST / public item GET
  service.py      review state machine, sensitive guard, diff, audit writer
  schemas.py      ReviewRequest validation (422 gates)
  constants.py    ticket literals (sensitive types, queue statuses, dictionaries)
  models.py       SdItem / AuditLog (unified 7 convention columns)
  stubs.py        S2-TAX / notification / queue-writeback stubs (injectable)
migrations/       Alembic 0001 (sd_item, audit_log)
tests/            32 tests on real PostgreSQL 16 (no SQLite, no create_all)
```

## Run & test

```bash
pip install -r requirements.txt
export SD_REVIEW_DATABASE_URL="postgresql+psycopg2://<user>:<password>@<db-host>:5432/sd_review"
alembic upgrade head
uvicorn sd_review.api:build_app --factory --host 0.0.0.0 --port 8000
```

Tests:

```bash
export SD_REVIEW_TEST_BASE_URL="postgresql+psycopg2://<user>:<password>@<db-host>:5432/postgres"
python -m pytest tests/ -q
```

Tests run against a real PostgreSQL 16: conftest creates `sd_review_test`,
drops/recreates the public schema and executes `alembic upgrade head` (the
migration file is the only schema source; no `create_all` anywhere).

Actor/role headers: `x-actor-id`, `x-actor-role` (`ops_director` |
`member_manager`). Deterministic fictional data only.

## Integration points (stubs per the ticket brief)

| Stub | Where | Real integration |
|---|---|---|
| S2-TAX tag_link write | `stubs.s2_tax_write_tag_link` | Replace with the real S2-TAX tag_link API; signature is the contract |
| Publisher notification | `stubs.notify_publisher` | Replace with the real notification service |
| Review-queue writeback | `stubs.queue_writeback` | Replace with the real queue store write; tests inject mocks to assert call counts |

Stack note (platform conventions): pgvector and Redis are part of the platform's
stack agreement; this ticket has no vector-search or cache requirement —
candidate duplicates arrive as precomputed JSONB from the upstream matching
ticket and are passed through, so neither is used here.

tag_link write semantics: tag_link records are written only on `approve`, after
the item row has been committed (stub store; the real S2-TAX call replaces it
at the same point).

## Offline / containerized run

```bash
docker compose up -d db          # PostgreSQL 16 (postgres:16-alpine) on :5432
export SD_REVIEW_DATABASE_URL="postgresql+psycopg2://sdreview:sdreview@<db-host>:5432/sd_review"
alembic upgrade head
uvicorn sd_review.api:build_app --factory --host 0.0.0.0 --port 8000
```

AI-extraction metadata contract: per-item `ai_meta` JSONB (separate column, not
mixed into the data keys) carries `confidences: {field: float}` and
`evidence_spans: {field: "source text excerpt"}` — the tag_link writer reads
these; approving an item whose AI fields lack the metadata fails with 422
before any state change (never fabricated defaults).

Fictional data only (示例供需条目, actor-demo-0001, pub-demo-0001); no client
name; no real personal or enterprise information; env-only configuration.
