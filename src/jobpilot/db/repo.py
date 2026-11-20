"""Database repository helpers for jobs, profiles, feedback, and audit logs."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from jobpilot.db.models import Feedback, IngestionRun, Job, LLMUsage, Profile
from jobpilot.schemas.job import JobCreate
from jobpilot.schemas.profile import ProfileCreate, ProfileUpdate


def get_job_by_source_and_id(db: Session, source: str, source_id: str) -> Job | None:
    """Retrieve an existing job record by source and source_id."""
    stmt = select(Job).where(Job.source == source, Job.source_id == source_id)
    return db.scalars(stmt).first()


def get_job_by_id(db: Session, job_id: UUID) -> Job | None:
    """Retrieve an existing job record by its primary key UUID."""
    stmt = select(Job).where(Job.id == job_id)
    return db.scalars(stmt).first()


def upsert_job(db: Session, job_data: JobCreate) -> tuple[Job, str]:
    """
    Idempotent job upsert based on content hash.

    Returns:
        tuple[Job, str]: (job_instance, action) where action is 'created', 'updated', or 'unchanged'.
    """
    now = datetime.now(UTC)
    existing = get_job_by_source_and_id(db, job_data.source, job_data.source_id)

    if existing is None:
        new_job = Job(
            source=job_data.source,
            source_id=job_data.source_id,
            url=job_data.url,
            title=job_data.title,
            company=job_data.company,
            location=job_data.location,
            is_remote=job_data.is_remote,
            country=job_data.country,
            seniority=job_data.seniority,
            skills=job_data.skills,
            must_haves=job_data.must_haves,
            nice_to_haves=job_data.nice_to_haves,
            salary_min=job_data.salary_min,
            salary_max=job_data.salary_max,
            salary_currency=job_data.salary_currency,
            description=job_data.description,
            content_hash=job_data.content_hash,
            embedding=job_data.embedding,
            status="active",
            posted_at=job_data.posted_at,
            first_seen_at=now,
            last_seen_at=now,
        )
        db.add(new_job)
        db.commit()
        db.refresh(new_job)
        return new_job, "created"

    if existing.content_hash == job_data.content_hash:
        existing.last_seen_at = now
        existing.status = "active"
        existing.expired_at = None
        db.commit()
        db.refresh(existing)
        return existing, "unchanged"

    # Content changed: update attributes and embedding
    existing.url = job_data.url
    existing.title = job_data.title
    existing.company = job_data.company
    existing.location = job_data.location
    existing.is_remote = job_data.is_remote
    existing.country = job_data.country
    existing.seniority = job_data.seniority
    existing.skills = job_data.skills
    existing.must_haves = job_data.must_haves
    existing.nice_to_haves = job_data.nice_to_haves
    existing.salary_min = job_data.salary_min
    existing.salary_max = job_data.salary_max
    existing.salary_currency = job_data.salary_currency
    existing.description = job_data.description
    existing.content_hash = job_data.content_hash
    if job_data.embedding is not None:
        existing.embedding = job_data.embedding
    existing.last_seen_at = now
    existing.status = "active"
    existing.expired_at = None

    db.commit()
    db.refresh(existing)
    return existing, "updated"


def expire_stale_jobs(db: Session, source: str, older_than_days: int) -> int:
    """
    Mark active jobs older than N days as expired.

    Returns:
        int: Number of expired jobs.
    """
    now = datetime.now(UTC)
    cutoff = now - timedelta(days=older_than_days)

    stmt = (
        select(Job)
        .where(Job.source == source)
        .where(Job.status == "active")
        .where(Job.last_seen_at < cutoff)
    )
    stale_jobs = list(db.scalars(stmt).all())
    for job in stale_jobs:
        job.status = "expired"
        job.expired_at = now

    db.commit()
    return len(stale_jobs)


def get_profile(db: Session, user_id: str) -> Profile | None:
    """Retrieve profile by user_id."""
    stmt = select(Profile).where(Profile.user_id == user_id)
    return db.scalars(stmt).first()


def upsert_profile(
    db: Session, user_id: str, profile_data: ProfileCreate | ProfileUpdate
) -> Profile:
    """Create or patch a user profile."""
    profile = get_profile(db, user_id)
    update_dict = profile_data.model_dump(exclude_unset=True)
    update_dict.pop("user_id", None)

    if profile is None:
        profile = Profile(user_id=user_id, **update_dict)
        db.add(profile)
    else:
        for key, value in update_dict.items():
            if value is not None:
                setattr(profile, key, value)
        profile.updated_at = datetime.now(UTC)

    db.commit()
    db.refresh(profile)
    return profile


def record_feedback(
    db: Session, user_id: str, job_id: UUID, signal: str, reason: str | None = None
) -> Feedback:
    """Save user interaction feedback (like, dislike, applied, hidden)."""
    feedback = Feedback(
        user_id=user_id,
        job_id=job_id,
        signal=signal,
        reason=reason,
    )
    db.add(feedback)
    db.commit()
    db.refresh(feedback)
    return feedback


def record_llm_usage(
    db: Session,
    request_id: str,
    purpose: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
    cost_usd: float,
    latency_ms: float,
) -> LLMUsage:
    """Record LLM token usage, cost, and latency."""
    usage = LLMUsage(
        request_id=request_id,
        purpose=purpose,
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cost_usd=cost_usd,
        latency_ms=latency_ms,
    )
    db.add(usage)
    db.commit()
    db.refresh(usage)
    return usage


def create_ingestion_run(db: Session, source: str) -> IngestionRun:
    """Create a new ingestion run record."""
    run = IngestionRun(source=source, status="running")
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def finish_ingestion_run(
    db: Session,
    run_id: UUID,
    jobs_new: int,
    jobs_updated: int,
    jobs_unchanged: int,
    jobs_expired: int,
    jobs_failed: int,
    tokens_used: int,
    status: str = "completed",
    error_message: str | None = None,
) -> IngestionRun:
    """Update ingestion run with final counts and status."""
    stmt = select(IngestionRun).where(IngestionRun.id == run_id)
    run = db.scalars(stmt).one()
    run.jobs_new = jobs_new
    run.jobs_updated = jobs_updated
    run.jobs_unchanged = jobs_unchanged
    run.jobs_expired = jobs_expired
    run.jobs_failed = jobs_failed
    run.tokens_used = tokens_used
    run.status = status
    run.error_message = error_message
    run.finished_at = datetime.now(UTC)
    db.commit()
    db.refresh(run)
    return run
