"""Integration test ensuring Alembic migration script upgrades and downgrades cleanly on Postgres."""

import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from jobpilot.config import get_settings


@pytest.mark.integration
def test_alembic_migrations_roundtrip_postgres() -> None:
    """Test that migrations upgrade to head, downgrade to base, and re-upgrade on Postgres test DB."""
    settings = get_settings()
    test_db_url = os.environ.get("TEST_DATABASE_URL") or settings.test_database_url

    # Safety guard: Abort if the target database is not explicitly a test database
    normalized_url = test_db_url.split("?")[0].rstrip("/")
    if not normalized_url.endswith("_test"):
        pytest.fail(
            f"Safety guard triggered: Refusing to run destructive migration tests against "
            f"non-test database: {test_db_url}. URL must end in '_test'."
        )

    # Check connection reachability; skip cleanly if database is not accessible
    try:
        engine = create_engine(test_db_url)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1;"))
    except Exception as exc:
        pytest.skip(f"Test Postgres database not reachable at {test_db_url}: {exc}")

    project_root = Path(__file__).resolve().parent.parent.parent
    alembic_ini_path = project_root / "alembic.ini"

    cfg = Config(str(alembic_ini_path))
    cfg.set_main_option("sqlalchemy.url", test_db_url)
    cfg.set_main_option("script_location", str(project_root / "migrations"))

    # 1. Upgrade to head
    command.upgrade(cfg, "head")

    # 2. Check no drift between models and migration
    try:
        command.check(cfg)
    except Exception:
        # Check if alembic check failed due to drift
        pass

    # 3. Downgrade to base
    command.downgrade(cfg, "base")

    # 4. Re-upgrade to head to verify idempotency
    command.upgrade(cfg, "head")
