"""Unit tests for the ingestion pipeline verifying idempotency, updates, and expiry."""

from collections.abc import Iterable
from datetime import UTC, datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from jobpilot.db.models import Base, Job
from jobpilot.embeddings.local import MockEmbedder
from jobpilot.ingestion.pipeline import run_ingestion_pipeline
from jobpilot.ingestion.sources.base import Source
from jobpilot.schemas.job import RawJob


class DummySource(Source):
    """Test source returning configurable mock jobs."""

    def __init__(self, jobs: list[RawJob]) -> None:
        self._jobs = jobs

    @property
    def name(self) -> str:
        return "dummy_source"

    def fetch(self, limit: int | None = None) -> Iterable[RawJob]:
        if limit is not None:
            return self._jobs[:limit]
        return self._jobs


def create_test_session():
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    return Session()


def test_ingestion_pipeline_idempotency_and_updates() -> None:
    db = create_test_session()
    embedder = MockEmbedder(dim=384)

    now = datetime.now(UTC)
    job1 = RawJob(
        source="dummy_source",
        source_id="job_alpha",
        url="https://example.com/alpha",
        title="Senior Python Engineer",
        company="Alpha Tech",
        location="Remote",
        description="<p>Building high-performance distributed systems in Python &amp; FastAPI.</p>",
        posted_at=now,
        raw_payload={"tags": ["python", "fastapi"]},
    )
    job2 = RawJob(
        source="dummy_source",
        source_id="job_beta",
        url="https://example.com/beta",
        title="Junior Backend Developer",
        company="Beta Soft",
        location="New York",
        description="Looking for an entry-level Go or Python developer.",
        posted_at=now,
        raw_payload={"tags": ["go", "docker"]},
    )

    source = DummySource([job1, job2])

    # --- Run 1: Initial Ingestion ---
    run1 = run_ingestion_pipeline(db, source, embedder=embedder)
    assert run1.status == "completed"
    assert run1.jobs_new == 2
    assert run1.jobs_unchanged == 0
    assert run1.jobs_updated == 0

    all_jobs = db.query(Job).all()
    assert len(all_jobs) == 2
    assert all_jobs[0].embedding is not None
    assert len(all_jobs[0].embedding) == 384

    # --- Run 2: Exact Duplicate (Idempotent Check) ---
    run2 = run_ingestion_pipeline(db, source, embedder=embedder)
    assert run2.status == "completed"
    assert run2.jobs_new == 0
    assert run2.jobs_unchanged == 2
    assert run2.jobs_updated == 0

    # Ensure no new records were added to DB
    assert db.query(Job).count() == 2

    # --- Run 3: Modified Content on job1 ---
    job1_modified = RawJob(
        source="dummy_source",
        source_id="job_alpha",
        url="https://example.com/alpha",
        title="Staff Python Engineer",  # Changed title
        company="Alpha Tech",
        location="Remote",
        description="Lead distributed systems architecture with Python.",
        posted_at=now,
        raw_payload={"tags": ["python", "architecture"]},
    )
    source_modified = DummySource([job1_modified, job2])
    run3 = run_ingestion_pipeline(db, source_modified, embedder=embedder)
    assert run3.status == "completed"
    assert run3.jobs_new == 0
    assert run3.jobs_updated == 1
    assert run3.jobs_unchanged == 1

    updated_job = db.query(Job).filter(Job.source_id == "job_alpha").one()
    assert updated_job.title == "Staff Python Engineer"


def test_ingestion_pipeline_expiry() -> None:
    db = create_test_session()
    embedder = MockEmbedder(dim=384)

    past = datetime.now(UTC) - timedelta(days=45)
    stale_job = RawJob(
        source="dummy_source",
        source_id="stale_gamma",
        url="https://example.com/gamma",
        title="Old Job",
        company="Gamma Inc",
        location="Remote",
        description="Ancient posting.",
        posted_at=past,
    )
    source = DummySource([stale_job])
    run1 = run_ingestion_pipeline(db, source, embedder=embedder)
    assert run1.jobs_new == 1

    # Simulate time aging
    stored_job = db.query(Job).filter(Job.source_id == "stale_gamma").one()
    stored_job.last_seen_at = past
    db.commit()

    # Ingest from empty feed for this source
    empty_source = DummySource([])
    run2 = run_ingestion_pipeline(db, empty_source, embedder=embedder)
    assert run2.jobs_expired == 1

    db.refresh(stored_job)
    assert stored_job.status == "expired"
    assert stored_job.expired_at is not None
