"""Ingestion pipeline orchestrating fetch, normalization, extraction, embedding, and expiry."""

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from jobpilot.config import get_settings
from jobpilot.db.models import IngestionRun
from jobpilot.db.repo import (
    create_ingestion_run,
    expire_stale_jobs,
    finish_ingestion_run,
    get_job_by_source_and_id,
    upsert_job,
)
from jobpilot.embeddings.base import Embedder
from jobpilot.embeddings.local import get_embedder
from jobpilot.ingestion.extract import extract_with_llm
from jobpilot.ingestion.normalize import canonicalize_url, compute_content_hash, strip_html
from jobpilot.ingestion.sources.base import Source
from jobpilot.logging import get_logger
from jobpilot.schemas.job import JobCreate

logger = get_logger(__name__)


def run_ingestion_pipeline(
    db: Session,
    source: Source,
    limit: int | None = None,
    embedder: Embedder | None = None,
    use_mock_embedder: bool = False,
) -> IngestionRun:
    """
    Execute end-to-end ingestion pipeline for a given job source.

    Returns the completed IngestionRun summary record.
    """
    settings = get_settings()
    if embedder is None:
        embedder = get_embedder(mock=use_mock_embedder)

    run = create_ingestion_run(db, source=source.name)
    logger.info("ingestion_pipeline_started", source=source.name, run_id=str(run.id))

    jobs_new = 0
    jobs_updated = 0
    jobs_unchanged = 0
    jobs_failed = 0
    total_tokens = 0

    try:
        raw_jobs = list(source.fetch(limit=limit))
        logger.info("raw_jobs_fetched", source=source.name, count=len(raw_jobs))

        for raw in raw_jobs:
            try:
                # 1. Normalize
                clean_title = strip_html(raw.title)
                clean_company = strip_html(raw.company)
                clean_desc = strip_html(raw.description)
                clean_url = canonicalize_url(raw.url)

                # 2. Content Hash
                content_hash = compute_content_hash(clean_title, clean_company, clean_desc)

                # 3. Lookup existing
                existing = get_job_by_source_and_id(db, source=raw.source, source_id=raw.source_id)

                if existing is not None and existing.content_hash == content_hash:
                    # Bump timestamp and keep active
                    existing.last_seen_at = datetime.now(UTC)
                    existing.status = "active"
                    db.commit()
                    jobs_unchanged += 1
                    continue

                # 4. Extraction
                extracted, tokens = extract_with_llm(raw, settings)
                total_tokens += tokens

                # 5. Embedding representation: title + skills + first 1500 chars of description
                skills_str = ", ".join(extracted.skills)
                embed_text = f"{clean_title}. Skills: {skills_str}. {clean_desc[:1500]}"
                vector = embedder.embed_texts([embed_text])[0]

                # 6. Upsert
                country = extracted.country[:100] if extracted.country else None
                salary_currency = extracted.salary_currency or raw.salary_currency
                if salary_currency:
                    salary_currency = salary_currency[:10]

                job_in = JobCreate(
                    source=raw.source[:50],
                    source_id=raw.source_id[:255],
                    url=clean_url,
                    title=clean_title[:255],
                    company=clean_company[:255],
                    location=strip_html(raw.location)[:255],
                    is_remote=extracted.is_remote,
                    country=country,
                    seniority=extracted.seniority[:50],
                    skills=extracted.skills,
                    must_haves=extracted.must_haves,
                    nice_to_haves=extracted.nice_to_haves,
                    salary_min=extracted.salary_min
                    if extracted.salary_min is not None
                    else raw.salary_min,
                    salary_max=extracted.salary_max
                    if extracted.salary_max is not None
                    else raw.salary_max,
                    salary_currency=salary_currency,
                    description=clean_desc,
                    content_hash=content_hash,
                    embedding=vector,
                    status="active",
                    posted_at=raw.posted_at or datetime.now(UTC),
                )

                _, action = upsert_job(db, job_in)
                if action == "created":
                    jobs_new += 1
                elif action == "updated":
                    jobs_updated += 1
                else:
                    jobs_unchanged += 1

            except Exception as item_err:
                db.rollback()
                logger.error(
                    "job_processing_failed",
                    source=raw.source,
                    source_id=raw.source_id,
                    error=str(item_err),
                )
                jobs_failed += 1

        # 7. Expiry
        jobs_expired = expire_stale_jobs(
            db, source=source.name, older_than_days=settings.ingestion_expiry_days
        )

        completed_run = finish_ingestion_run(
            db=db,
            run_id=run.id,
            jobs_new=jobs_new,
            jobs_updated=jobs_updated,
            jobs_unchanged=jobs_unchanged,
            jobs_expired=jobs_expired,
            jobs_failed=jobs_failed,
            tokens_used=total_tokens,
            status="completed",
        )
        logger.info(
            "ingestion_pipeline_finished",
            source=source.name,
            new=jobs_new,
            updated=jobs_updated,
            unchanged=jobs_unchanged,
            expired=jobs_expired,
            failed=jobs_failed,
        )
        return completed_run

    except Exception as run_err:
        db.rollback()
        logger.error("ingestion_run_fatal_error", source=source.name, error=str(run_err))
        return finish_ingestion_run(
            db=db,
            run_id=run.id,
            jobs_new=jobs_new,
            jobs_updated=jobs_updated,
            jobs_unchanged=jobs_unchanged,
            jobs_expired=0,
            jobs_failed=jobs_failed,
            tokens_used=total_tokens,
            status="failed",
            error_message=str(run_err),
        )
