"""Integration tests verifying vector search (REAL embedder) and FTS sanity on Postgres."""

import os
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import create_engine, text

from jobpilot.config import get_settings
from jobpilot.embeddings.local import SentenceTransformerEmbedder


def _get_test_engine():
    settings = get_settings()
    test_db_url = os.environ.get("TEST_DATABASE_URL") or settings.test_database_url

    if not test_db_url.split("?")[0].rstrip("/").endswith("_test"):
        pytest.fail("Safety guard: Refusing to run tests against non-test database")

    try:
        engine = create_engine(test_db_url, connect_args={"connect_timeout": 3})
        with engine.connect() as conn:
            conn.execute(text("SELECT 1;"))
        return engine
    except Exception as exc:
        pytest.skip(f"Test Postgres database not reachable: {exc}")


@pytest.mark.integration
def test_vector_search_sanity_with_real_embedder() -> None:
    """Insert 3 jobs with the REAL embedder (BAAI/bge-small-en-v1.5).

    Query 'python backend developer' via pgvector cosine distance (<=>).
    Assert Python backend job ranks #1.
    """
    engine = _get_test_engine()
    embedder = SentenceTransformerEmbedder(model_name="BAAI/bge-small-en-v1.5")
    assert embedder.dimension == 384

    docs = [
        (
            "backend_python",
            "Senior Python Developer",
            "Build scalable backend services, async APIs in FastAPI, and database operations in PostgreSQL.",
        ),
        (
            "frontend_react",
            "Frontend React Engineer",
            "Design responsive user interfaces, state management, and web components using React, Next.js, and CSS.",
        ),
        (
            "sales_executive",
            "Enterprise Account Executive",
            "Drive B2B sales cycles, manage enterprise client pipelines, and achieve quarterly SaaS revenue quotas.",
        ),
    ]

    now = datetime.now(UTC)

    with engine.begin() as conn:
        conn.execute(text("DELETE FROM jobs WHERE source = 'real_embed_test';"))

        for tag, title, desc in docs:
            job_id = uuid.uuid4()
            embed_text = f"{title}. {desc}"
            vector = embedder.embed_texts([embed_text])[0]
            vector_str = f"[{','.join(str(x) for x in vector)}]"

            conn.execute(
                text("""
                    INSERT INTO jobs (
                        id, source, source_id, url, title, company,
                        skills, must_haves, nice_to_haves, description,
                        content_hash, embedding, status, posted_at, first_seen_at, last_seen_at
                    ) VALUES (
                        :id, 'real_embed_test', :source_id, :url, :title, 'TestCorp',
                        ARRAY[]::varchar[], ARRAY[]::varchar[], ARRAY[]::varchar[], :description,
                        :hash, CAST(:embedding AS vector), 'active', :now, :now, :now
                    );
                """),
                {
                    "id": job_id,
                    "source_id": f"real_{tag}",
                    "url": f"https://example.com/test/{tag}",
                    "title": title,
                    "description": desc,
                    "hash": f"hash_{tag}",
                    "embedding": vector_str,
                    "now": now,
                },
            )

        query_vec = embedder.embed_query("python backend developer")
        query_vec_str = f"[{','.join(str(x) for x in query_vec)}]"

        results = conn.execute(
            text("""
                SELECT source_id, title, embedding <=> CAST(:q_vec AS vector) AS cosine_distance
                FROM jobs
                WHERE source = 'real_embed_test'
                ORDER BY cosine_distance ASC;
            """),
            {"q_vec": query_vec_str},
        ).fetchall()

        assert len(results) == 3
        top_source_id, top_title, top_distance = results[0]
        assert top_source_id == "real_backend_python", (
            f"Expected backend_python to rank first, got {top_source_id} ({top_title})"
        )
        assert top_distance < results[1][2]
        assert top_distance < results[2][2]


@pytest.mark.integration
def test_fts_search_sanity_postgres() -> None:
    """Verify generated fts tsvector + ts_rank_cd ranks Python job above Sales job."""
    engine = _get_test_engine()
    now = datetime.now(UTC)

    with engine.begin() as conn:
        conn.execute(text("DELETE FROM jobs WHERE source = 'fts_sanity_test';"))

        rows = [
            (
                "fts_python",
                "Senior Python Developer",
                "Build scalable Python backend services with FastAPI and Postgres.",
            ),
            (
                "fts_sales",
                "Enterprise Account Executive",
                "Drive B2B sales cycles and achieve quarterly SaaS revenue quotas.",
            ),
        ]

        for source_id, title, desc in rows:
            conn.execute(
                text("""
                    INSERT INTO jobs (
                        id, source, source_id, url, title, company,
                        skills, must_haves, nice_to_haves, description,
                        content_hash, status, posted_at, first_seen_at, last_seen_at
                    ) VALUES (
                        :id, 'fts_sanity_test', :source_id, :url, :title, 'TestCorp',
                        ARRAY[]::varchar[], ARRAY[]::varchar[], ARRAY[]::varchar[], :description,
                        :hash, 'active', :now, :now, :now
                    );
                """),
                {
                    "id": uuid.uuid4(),
                    "source_id": source_id,
                    "url": f"https://example.com/{source_id}",
                    "title": title,
                    "description": desc,
                    "hash": f"hash_{source_id}",
                    "now": now,
                },
            )

        results = conn.execute(
            text("""
                SELECT source_id, ts_rank_cd(fts, to_tsquery('english', 'python')) AS rank
                FROM jobs
                WHERE source = 'fts_sanity_test'
                ORDER BY rank DESC;
            """)
        ).fetchall()

        assert len(results) == 2
        assert results[0][0] == "fts_python"
        assert results[0][1] > results[1][1]
        assert results[1][1] == 0.0
