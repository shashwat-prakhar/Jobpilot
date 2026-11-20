"""Unit tests for models and repository CRUD operations using an in-memory database."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from jobpilot.db.models import Base
from jobpilot.db.repo import expire_stale_jobs, upsert_job, upsert_profile
from jobpilot.schemas.job import JobCreate
from jobpilot.schemas.profile import ProfileCreate, ProfileUpdate


def get_test_db():
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    return Session()


def test_job_create_schema() -> None:
    job = JobCreate(
        source="remoteok",
        source_id="12345",
        url="https://remoteok.com/job/12345",
        title="Software Engineer",
        company="Tech Inc",
        description="Great role",
        content_hash="abc123hash",
        posted_at=datetime.now(UTC),
    )
    assert job.source == "remoteok"
    assert job.status == "active"
    assert job.seniority == "unknown"


def test_repo_upsert_and_idempotency() -> None:
    db = get_test_db()
    now = datetime.now(UTC)
    job_data = JobCreate(
        source="remoteok",
        source_id="job_001",
        url="https://remoteok.com/job/job_001",
        title="Python Developer",
        company="PyCorp",
        description="Write clean Python code",
        content_hash="hash_v1",
        posted_at=now,
    )

    # 1. First upsert -> created
    job, action = upsert_job(db, job_data)
    assert action == "created"
    assert job.title == "Python Developer"
    assert job.status == "active"

    # 2. Second upsert with identical content -> unchanged
    job_dup, action_dup = upsert_job(db, job_data)
    assert action_dup == "unchanged"
    assert job_dup.id == job.id

    # 3. Third upsert with changed content -> updated
    updated_data = JobCreate(
        source="remoteok",
        source_id="job_001",
        url="https://remoteok.com/job/job_001",
        title="Lead Python Developer",
        company="PyCorp",
        description="Lead python team",
        content_hash="hash_v2",
        posted_at=now,
    )
    job_updated, action_updated = upsert_job(db, updated_data)
    assert action_updated == "updated"
    assert job_updated.title == "Lead Python Developer"
    assert job_updated.content_hash == "hash_v2"


def test_repo_expire_stale_jobs() -> None:
    db = get_test_db()
    past = datetime.now(UTC) - timedelta(days=40)
    job_data = JobCreate(
        source="remoteok",
        source_id="stale_001",
        url="https://remoteok.com/job/stale_001",
        title="Old Job",
        company="OldCorp",
        description="Old role description",
        content_hash="old_hash",
        posted_at=past,
    )
    job, _ = upsert_job(db, job_data)
    job.last_seen_at = past
    db.commit()

    expired_count = expire_stale_jobs(db, source="remoteok", older_than_days=30)
    assert expired_count == 1
    assert job.status == "expired"
    assert job.expired_at is not None


def test_repo_profile_upsert_and_patch() -> None:
    db = get_test_db()
    profile_data = ProfileCreate(
        user_id="user_123",
        skills=["python", "fastapi"],
        target_titles=["Backend Engineer"],
    )
    profile = upsert_profile(db, "user_123", profile_data)
    assert profile.user_id == "user_123"
    assert "fastapi" in profile.skills

    # Patch profile
    patch = ProfileUpdate(skills=["python", "fastapi", "docker"], years_experience=5)
    updated = upsert_profile(db, "user_123", patch)
    assert updated.years_experience == 5
    assert "docker" in updated.skills
