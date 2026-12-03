"""Command-line interface for running job ingestion sources."""

import argparse
import sys
import time

from jobpilot.db.session import SessionLocal
from jobpilot.ingestion.pipeline import run_ingestion_pipeline
from jobpilot.ingestion.sources.hn_hiring import HNHiringSource
from jobpilot.ingestion.sources.remoteok import RemoteOKSource
from jobpilot.logging import configure_logging, get_logger

logger = get_logger(__name__)


def build_parser() -> argparse.ArgumentParser:
    """Build CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="jobpilot.ingestion.cli",
        description="JobPilot job ingestion CLI",
    )
    subparsers = parser.add_subparsers(dest="subcommand", required=True)

    run_parser = subparsers.add_parser("run", help="Run ingestion for a source")
    run_parser.add_argument(
        "--source",
        type=str,
        default="remoteok",
        choices=["remoteok", "hn_hiring"],
        help="Job source to ingest from",
    )
    run_parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of postings to fetch",
    )
    run_parser.add_argument(
        "--mock-embedder",
        action="store_true",
        help="Use deterministic mock embedder without downloading model weights",
    )
    return parser


def main(args: list[str] | None = None) -> int:
    """CLI entrypoint."""
    configure_logging()
    parser = build_parser()
    parsed = parser.parse_args(args)

    logger.info("ingestion_cli_invoked", subcommand=parsed.subcommand, source=parsed.source)

    if parsed.source == "remoteok":
        source = RemoteOKSource()
    elif parsed.source == "hn_hiring":
        source = HNHiringSource()
    else:
        logger.error("unknown_source", source=parsed.source)
        return 1

    start_time = time.perf_counter()
    with SessionLocal() as db:
        run_record = run_ingestion_pipeline(
            db=db,
            source=source,
            limit=parsed.limit,
            use_mock_embedder=parsed.mock_embedder,
        )
    duration_s = round(time.perf_counter() - start_time, 2)

    logger.info(
        "ingestion_run_completed",
        status=run_record.status,
        new=run_record.jobs_new,
        updated=run_record.jobs_updated,
        unchanged=run_record.jobs_unchanged,
        expired=run_record.jobs_expired,
        failed=run_record.jobs_failed,
        tokens_used=run_record.tokens_used,
        duration_s=duration_s,
    )
    print(
        f"Ingestion summary ({parsed.source}): status={run_record.status} | "
        f"new={run_record.jobs_new} updated={run_record.jobs_updated} "
        f"unchanged={run_record.jobs_unchanged} expired={run_record.jobs_expired} "
        f"failed={run_record.jobs_failed} | tokens_used={run_record.tokens_used} | "
        f"duration={duration_s:.2f}s"
    )
    return 0 if run_record.status == "completed" else 1


if __name__ == "__main__":
    sys.exit(main())
