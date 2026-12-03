"""Integration test verifying end-to-end ingestion pipeline on real Postgres."""

import os
from datetime import UTC, datetime

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from jobpilot.config import get_settings
from jobpilot.embeddings.local import MockEmbedder
from jobpilot.ingestion.pipeline import run_ingestion_pipeline
from jobpilot.ingestion.sources.base import Source
from jobpilot.schemas.job import RawJob


class PostgresDummySource(Source):
    def __init__(self, jobs: list[RawJob], name: str = "pg_dummy_source") -> None:
        self._jobs = jobs
        self._name = name

    @property
    def name(self) -> str:
        return self._name

    def fetch(self, limit: int | None = None):
        return self._jobs[:limit] if limit is not None else self._jobs


@pytest.mark.integration
def test_pipeline_postgres_idempotent_rerun() -> None:
    """Run pipeline twice on real Postgres; second run must report 0 new, 0 re-embedded."""
    settings = get_settings()
    test_db_url = os.environ.get("TEST_DATABASE_URL") or settings.test_database_url

    if not test_db_url.split("?")[0].rstrip("/").endswith("_test"):
        pytest.fail("Safety guard: Refusing to run tests against non-test database")

    try:
        engine = create_engine(test_db_url, connect_args={"connect_timeout": 3})
        with engine.connect() as conn:
            conn.execute(text("SELECT 1;"))
    except Exception as exc:
        pytest.skip(f"Test Postgres database not reachable: {exc}")

    session_factory = sessionmaker(bind=engine)
    db = session_factory()

    try:
        # Clean test records for this dummy source
        db.execute(text("DELETE FROM jobs WHERE source = 'pg_dummy_source';"))
        db.commit()

        embedder = MockEmbedder(dim=384)
        now = datetime.now(UTC)

        jobs = [
            RawJob(
                source="pg_dummy_source",
                source_id="pg_001",
                url="https://example.com/pg1",
                title="Staff Reliability Engineer",
                company="DataInfra Corp",
                location="Remote",
                description="Manage global Kubernetes, Terraform, and PostgreSQL infrastructure.",
                salary_min=160000,
                salary_max=210000,
                salary_currency="USD",
                posted_at=now,
            ),
            RawJob(
                source="pg_dummy_source",
                source_id="pg_002",
                url="https://example.com/pg2",
                title="Lead Fullstack Developer",
                company="AppStack",
                location="Remote",
                description="Fullstack web apps with TypeScript, React, and FastAPI.",
                salary_min=140000,
                salary_max=180000,
                salary_currency="USD",
                posted_at=now,
            ),
        ]

        source = PostgresDummySource(jobs)

        # Run 1: First ingestion
        run1 = run_ingestion_pipeline(db, source, embedder=embedder)
        assert run1.status == "completed"
        assert run1.jobs_new == 2
        assert run1.jobs_updated == 0
        assert run1.jobs_unchanged == 0

        embed_calls_run1 = embedder.call_count
        assert embed_calls_run1 == 2

        # Run 2: Second ingestion with exact same data (Idempotent)
        run2 = run_ingestion_pipeline(db, source, embedder=embedder)
        assert run2.status == "completed"
        assert run2.jobs_new == 0
        assert run2.jobs_updated == 0
        assert run2.jobs_unchanged == 2

        # Assert zero re-embedding occurred on second run
        assert embedder.call_count == embed_calls_run1
    finally:
        db.close()
