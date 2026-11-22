"""Unit tests for Pydantic schemas validating job, extraction, and profile contracts."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from jobpilot.schemas.job import JobCreate, JobExtraction, RankedJob, RawJob
from jobpilot.schemas.profile import ProfileCreate, ProfileUpdate


def test_raw_job_schema_valid() -> None:
    job = RawJob(
        source="remoteok",
        source_id="123",
        url="https://remoteok.com/l/123",
        title="Software Engineer",
        company="Tech Corp",
        description="Write code",
        salary_min=100000,
        salary_max=150000,
        salary_currency="USD",
    )
    assert job.source == "remoteok"
    assert job.salary_min == 100000
    assert job.salary_max == 150000
    assert job.location == ""


def test_raw_job_schema_missing_required() -> None:
    with pytest.raises(ValidationError):
        # Missing title, company, description
        RawJob.model_validate(
            {"source": "remoteok", "source_id": "123", "url": "https://example.com"}
        )


def test_job_extraction_valid() -> None:
    extraction = JobExtraction(
        title="Senior Python Engineer",
        company="Acme",
        seniority="senior",
        skills=["python", "fastapi"],
        must_haves=["5+ years Python"],
        nice_to_haves=["docker"],
        salary_min=120000,
        salary_max=160000,
        salary_currency="USD",
        is_remote=True,
        country="United States",
    )
    assert extraction.seniority == "senior"
    assert extraction.is_remote is True
    assert "fastapi" in extraction.skills


def test_job_extraction_invalid_seniority_rejected() -> None:
    with pytest.raises(ValidationError):
        JobExtraction(
            title="Engineer",
            company="Acme",
            seniority="ultra_senior",  # Invalid seniority literal
        )


def test_job_create_schema_valid() -> None:
    job = JobCreate(
        source="remoteok",
        source_id="12345",
        url="https://remoteok.com/job/12345",
        title="Software Engineer",
        company="Tech Inc",
        description="Great role",
        content_hash="abc123hash",
        posted_at=datetime.now(UTC),
        seniority="mid",
    )
    assert job.source == "remoteok"
    assert job.status == "active"
    assert job.seniority == "mid"


def test_job_create_schema_invalid_status_rejected() -> None:
    with pytest.raises(ValidationError):
        JobCreate(
            source="remoteok",
            source_id="12345",
            url="https://remoteok.com/job/12345",
            title="Software Engineer",
            company="Tech Inc",
            description="Great role",
            content_hash="abc123hash",
            posted_at=datetime.now(UTC),
            status="pending",  # Invalid status (only 'active' or 'expired')
        )


def test_profile_create_and_update() -> None:
    create = ProfileCreate(
        user_id="user_1",
        skills=["python", "docker"],
        years_experience=4,
        target_titles=["Backend Engineer"],
    )
    assert create.user_id == "user_1"
    assert create.years_experience == 4

    # Negative experience should fail
    with pytest.raises(ValidationError):
        ProfileCreate(user_id="user_2", years_experience=-1)

    # Partial update schema
    patch = ProfileUpdate(min_salary=90000)
    dumped = patch.model_dump(exclude_unset=True)
    assert dumped == {"min_salary": 90000}


def test_ranked_job_schema() -> None:
    ranked = RankedJob(
        id=uuid4(),
        source="remoteok",
        source_id="999",
        url="https://example.com/999",
        title="Staff Engineer",
        company="ScaleUp",
        description="Scale systems",
        content_hash="hash999",
        first_seen_at=datetime.now(UTC),
        last_seen_at=datetime.now(UTC),
        posted_at=datetime.now(UTC),
        rank=1,
        fit_score=0.92,
        bm25_rank=2,
        vec_rank=1,
        reasons=["Strong Python match"],
    )
    assert ranked.rank == 1
    assert ranked.fit_score == 0.92
    assert ranked.reasons == ["Strong Python match"]
