"""Unit test ensuring Alembic migration script upgrades and downgrades cleanly."""

import os
import tempfile
from pathlib import Path

from alembic import command
from alembic.config import Config


def test_alembic_migrations_roundtrip() -> None:
    """Test that migrations upgrade to head and downgrade to base without error."""
    project_root = Path(__file__).resolve().parent.parent.parent
    alembic_ini_path = project_root / "alembic.ini"

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        db_path = tmp.name

    try:
        sqlite_url = f"sqlite:///{db_path}"
        cfg = Config(str(alembic_ini_path))
        cfg.set_main_option("sqlalchemy.url", sqlite_url)
        cfg.set_main_option("script_location", str(project_root / "migrations"))

        # Upgrade to head
        command.upgrade(cfg, "head")

        # Downgrade to base
        command.downgrade(cfg, "base")

        # Upgrade again to ensure idempotency
        command.upgrade(cfg, "head")
    finally:
        if os.path.exists(db_path):
            try:
                os.remove(db_path)
            except OSError:
                pass
