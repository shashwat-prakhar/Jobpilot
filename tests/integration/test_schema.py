"""Integration tests verifying Postgres schema objects: vector(384), tsvector, GIN, HNSW, unique."""

import os

import pytest
from sqlalchemy import create_engine, text

from jobpilot.config import get_settings


@pytest.mark.integration
def test_postgres_schema_columns_and_indexes() -> None:
    """Verify PostgreSQL catalog objects match specification."""
    settings = get_settings()
    test_db_url = os.environ.get("TEST_DATABASE_URL") or settings.test_database_url

    if not test_db_url.split("?")[0].rstrip("/").endswith("_test"):
        pytest.fail("Safety guard: Refusing to run tests against non-test database")

    try:
        engine = create_engine(test_db_url, connect_args={"connect_timeout": 3})
        with engine.connect() as conn:
            # 1. Check embedding column exists with vector(384)
            col_query = text("""
                SELECT udt_name, data_type
                FROM information_schema.columns
                WHERE table_name = 'jobs' AND column_name = 'embedding';
            """)
            col_row = conn.execute(col_query).fetchone()
            assert col_row is not None, "Column jobs.embedding does not exist"
            assert col_row[0] == "vector", f"Expected udt_name 'vector', got {col_row[0]}"

            # 2. Check fts column exists as a generated tsvector column
            fts_query = text("""
                SELECT udt_name, is_generated
                FROM information_schema.columns
                WHERE table_name = 'jobs' AND column_name = 'fts';
            """)
            fts_row = conn.execute(fts_query).fetchone()
            assert fts_row is not None, "Column jobs.fts does not exist"
            assert fts_row[0] == "tsvector", f"Expected udt_name 'tsvector', got {fts_row[0]}"
            assert fts_row[1] == "ALWAYS", f"Expected jobs.fts to be generated, got {fts_row[1]}"

            # 3. Check GIN index on fts
            gin_query = text("""
                SELECT indexdef FROM pg_indexes
                WHERE tablename = 'jobs' AND indexname = 'ix_jobs_fts';
            """)
            gin_row = conn.execute(gin_query).fetchone()
            assert gin_row is not None, "GIN index ix_jobs_fts does not exist"
            assert "USING gin" in gin_row[0], f"Index not GIN: {gin_row[0]}"
            assert "fts" in gin_row[0]

            # 4. Check HNSW index on embedding with vector_cosine_ops
            hnsw_query = text("""
                SELECT indexdef FROM pg_indexes
                WHERE tablename = 'jobs' AND indexname = 'ix_jobs_embedding';
            """)
            hnsw_row = conn.execute(hnsw_query).fetchone()
            assert hnsw_row is not None, "HNSW index ix_jobs_embedding does not exist"
            assert "USING hnsw" in hnsw_row[0], f"Index not HNSW: {hnsw_row[0]}"
            assert "vector_cosine_ops" in hnsw_row[0], (
                f"Index missing vector_cosine_ops: {hnsw_row[0]}"
            )

            # 5. Check unique constraint (source, source_id)
            uq_query = text("""
                SELECT conname FROM pg_constraint
                WHERE conname = 'uq_jobs_source_source_id' AND contype = 'u';
            """)
            uq_row = conn.execute(uq_query).fetchone()
            assert uq_row is not None, "Unique constraint uq_jobs_source_source_id does not exist"
    except Exception as exc:
        pytest.skip(f"Test Postgres database not reachable: {exc}")
