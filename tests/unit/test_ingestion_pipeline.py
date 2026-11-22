"""Unit tests for the ingestion pipeline verifying idempotency, embedder call counts, and expiry."""

from collections.abc import Iterable
from datetime import UTC, datetime, timedelta

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from jobpilot.db.models import Base, Job
from jobpilot.embeddings.local import MockEmbedder
from jobpilot.ingestion.pipeline import run_ingestion_pipeline
from jobpilot.ingestion.sources.base import Source
from jobpilot.schemas.job import RawJob


class DummySource(Source):
    """Test source returning configurable mock jobs."""

    def __init__(self, jobs: list[RawJob], name: str = "dummy_source") -> None:
        self._jobs = jobs
        self._name = name

    @property
    def name(self) -> str:
        return self._name

    def fetch(self, limit: int | None = None) -> Iterable[RawJob]:
        if limit is not None:
            return self._jobs[:limit]
        return self._jobs


def create_test_session():
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    return Session()


def test_ingestion_pipeline_idempotency_and_embed_call_counts() -> None:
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

    # Assert embed call count after initial run
    initial_embed_calls = embedder.call_count
    assert initial_embed_calls == 2

    # --- Run 2: Exact Duplicate (Idempotent Check) ---
    run2 = run_ingestion_pipeline(db, source, embedder=embedder)
    assert run2.status == "completed"
    assert run2.jobs_new == 0
    assert run2.jobs_unchanged == 2
    assert run2.jobs_updated == 0

    # Assert embedder was NOT called for unchanged jobs
    assert embedder.call_count == initial_embed_calls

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

    # Assert embedder was called exactly once for the updated job
    assert embedder.call_count == initial_embed_calls + 1

    updated_job = db.query(Job).filter(Job.source_id == "job_alpha").one()
    assert updated_job.title == "Staff Python Engineer"


def test_ingestion_pipeline_expiry_scoped_to_source_and_excluded_from_search() -> None:
    """Stale jobs are expired only for their specific source; active queries exclude expired jobs."""
    db = create_test_session()
    embedder = MockEmbedder(dim=384)

    past = datetime.now(UTC) - timedelta(days=45)

    # Job from source A
    job_src_a = RawJob(
        source="source_a",
        source_id="job_a_1",
        url="https://example.com/a1",
        title="Old Job Source A",
        company="A Corp",
        location="Remote",
        description="Source A posting.",
        posted_at=past,
    )
    # Job from source B
    job_src_b = RawJob(
        source="source_b",
        source_id="job_b_1",
        url="https://example.com/b1",
        title="Old Job Source B",
        company="B Corp",
        location="Remote",
        description="Source B posting.",
        posted_at=past,
    )

    src_a = DummySource([job_src_a], name="source_a")
    src_b = DummySource([job_src_b], name="source_b")

    run_ingestion_pipeline(db, src_a, embedder=embedder)
    run_ingestion_pipeline(db, src_b, embedder=embedder)

    # Simulate aging both jobs in DB
    db_job_a = db.query(Job).filter(Job.source_id == "job_a_1").one()
    db_job_b = db.query(Job).filter(Job.source_id == "job_b_1").one()
    db_job_a.last_seen_at = past
    db_job_b.last_seen_at = past
    db.commit()

    # Run ingestion for source_a only with an empty feed
    empty_src_a = DummySource([], name="source_a")
    run_a = run_ingestion_pipeline(db, empty_src_a, embedder=embedder)
    assert run_a.jobs_expired == 1

    db.refresh(db_job_a)
    db.refresh(db_job_b)

    # Job A is expired, but Job B remains active
    assert db_job_a.status == "expired"
    assert db_job_a.expired_at is not None
    assert db_job_b.status == "active"
    assert db_job_b.expired_at is None

    # Excluded from active queries
    active_jobs = list(db.scalars(select(Job).where(Job.status == "active")).all())
    active_ids = [j.source_id for j in active_jobs]
    assert "job_a_1" not in active_ids
    assert "job_b_1" in active_ids


def test_pipeline_salary_survives_from_source_to_database_with_zero_becoming_none() -> None:
    """Verify salary values survive from source to DB, and salary 0 maps to None."""
    db = create_test_session()
    embedder = MockEmbedder(dim=384)

    job_zero_salary = RawJob(
        source="remoteok",
        source_id="salary_test_001",
        url="https://remoteok.com/l/salary_test_001",
        title="Zero Salary Engineer",
        company="Zero Inc",
        location="Remote",
        description="Posting with salary 0 in raw source",
        salary_min=0,  # Explicit 0 from source
        salary_max=0,  # Explicit 0 from source
        posted_at=datetime.now(UTC),
    )
    job_positive_salary = RawJob(
        source="remoteok",
        source_id="salary_test_002",
        url="https://remoteok.com/l/salary_test_002",
        title="Staff Compensation Architect",
        company="CompCorp",
        location="Remote",
        description="Competitive role with known salary",
        salary_min=135000,
        salary_max=175000,
        salary_currency="USD",
        posted_at=datetime.now(UTC),
    )

    source = DummySource([job_zero_salary, job_positive_salary], name="remoteok")
    run_ingestion_pipeline(db, source, embedder=embedder)

    # In database:
    # 1. Job with salary 0 must have salary_min and salary_max as None
    row_zero = db.query(Job).filter(Job.source_id == "salary_test_001").one()
    assert row_zero.salary_min is None
    assert row_zero.salary_max is None

    # 2. Job with real salary must survive completely into database
    row_positive = db.query(Job).filter(Job.source_id == "salary_test_002").one()
    assert row_positive.salary_min == 135000
    assert row_positive.salary_max == 175000
    assert row_positive.salary_currency == "USD"
