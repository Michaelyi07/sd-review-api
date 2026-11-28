"""Test fixtures: real PostgreSQL 16 via alembic migrations (no create_all, no SQLite)."""
import os
import sys
import uuid
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

TEST_DB = "sd_review_test"


def _base_url() -> str:
    url = os.environ.get("SD_REVIEW_TEST_BASE_URL")
    if not url:
        raise RuntimeError(
            "SD_REVIEW_TEST_BASE_URL is not set "
            "(example: postgresql+psycopg2://<user>:<password>@<db-host>:5432/postgres)"
        )
    return url


@pytest.fixture(scope="session")
def migrated_database():
    from sqlalchemy.engine.url import make_url

    base = make_url(_base_url())
    test_url = base.set(database=TEST_DB).render_as_string(hide_password=False)
    os.environ["SD_REVIEW_DATABASE_URL"] = test_url

    admin = create_engine(base.render_as_string(hide_password=False), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :d"), {"d": TEST_DB}
        ).first()
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{TEST_DB}"'))
        conn.execute(text(f"DROP DATABASE IF EXISTS {TEST_DB}_old"))
    admin.dispose()

    eng = create_engine(test_url, isolation_level="AUTOCOMMIT")
    with eng.connect() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    eng.dispose()

    cfg = Config(str(REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "migrations"))
    command.upgrade(cfg, "head")
    yield


@pytest.fixture()
def engine(migrated_database):
    eng = create_engine(os.environ["SD_REVIEW_DATABASE_URL"])
    yield eng
    eng.dispose()


@pytest.fixture()
def clean_tables(engine):
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE sd_item, audit_log CASCADE"))
    yield engine


@pytest.fixture()
def session(clean_tables):
    from sqlalchemy.orm import Session

    with Session(clean_tables) as s:
        yield s


@pytest.fixture(autouse=True)
def clean_stubs():
    from sd_review import stubs

    stubs.reset_all()
    yield
    stubs.reset_all()


@pytest.fixture()
def app(clean_tables):
    from sd_review.api import build_app

    return build_app()


@pytest.fixture()
def client(app):
    from fastapi.testclient import TestClient

    return TestClient(app)


def make_item(session, *, demand_type="采购", title="示例供需条目", sensitive=False,
              ai_extract=None, status="pending_review", visibility="staff_only"):
    """Fixture factory: fictional supply-demand items with AI-extracted fields."""
    import datetime as dt

    from sd_review.models import SdItem

    if ai_extract is None:
        ai_extract = {
            "title": title,
            "demand_type": demand_type,
            "quantity": "10 间",
            "location": "示例空间一号站 3 层",
        }
    now = dt.datetime.now(dt.timezone.utc)
    item = SdItem(
        id=uuid.uuid4(),
        title=title,
        demand_type=demand_type,
        status=status,
        visibility=visibility,
        ai_extract=ai_extract,
        ai_meta={
            "confidences": {"title": 0.95, "demand_type": 0.99, "quantity": 0.82, "location": 0.9},
            "evidence_spans": {
                "title": "需求标题：示例供需条目",
                "demand_type": "需求类型：采购",
                "quantity": "数量：10 间",
                "location": "地点：示例空间一号站 3 层",
            },
        },
        candidate_duplicates=[{"item_ref": "sd-demo-0099", "similarity": 0.87}] if sensitive else [],
        submitted_at=now,
        review_deadline=now + dt.timedelta(hours=48),
        created_by="pub-demo-0001",
        publisher_id="pub-demo-0001",
    )
    session.add(item)
    session.commit()
    return item
