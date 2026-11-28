"""Configuration — env-only (no secrets in code)."""
import os


def database_url() -> str:
    url = os.environ.get("SD_REVIEW_DATABASE_URL")
    if not url:
        raise RuntimeError(
            "SD_REVIEW_DATABASE_URL is not set "
            "(example: postgresql+psycopg2://<user>:<password>@<db-host>:5432/sd_review)"
        )
    return url


DEFAULT_ORG_ID = "org-demo-0000"
DEFAULT_SITE_ID = "site-demo-0001"
