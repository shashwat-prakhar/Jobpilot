# JobPilot

> **JobPilot** is an agentic job-matching assistant combining hybrid semantic search, cross-encoder reranking, transparent personalization, and Claude-powered conversational tool use.

---

## Features
- **Automated Multi-Source Ingestion:** Continuous fetching (RemoteOK, HN "Who is hiring?"), deduplication via SHA-256 content hashes, structured extraction (Anthropic Claude with deterministic heuristic fallback), local batch embedding (`BAAI/bge-small-en-v1.5`), and stale job expiry.
- **Hybrid Retrieval Pipeline:** SQL hard constraints + PostgreSQL BM25 FTS (`tsvector`) + pgvector cosine similarity + Reciprocal Rank Fusion (RRF) + Cross-Encoder reranking.
- **Transparent Personalization:** Dynamic scoring adjustments based on user profile skills, target titles, excluded industries, and feedback signals (like/dislike/applied).
- **Agentic Chat with Memory:** Claude agent equipped with validated tools (`search_jobs`, `get_job_details`, `compare_jobs`, `update_profile`, `save_feedback`, `skill_gap`), persistent profile memory, and rolling conversational summary.
- **Evaluation Harness & CI Gate:** ~50 golden queries, standard metrics (Recall@10, MRR, nDCG@10), LLM-judge for groundedness, ablation benchmarking, and automated regression blocking.

---

## Quickstart

### Prerequisites
- Python 3.11+
- Docker & Docker Compose (for PostgreSQL 16 + pgvector)

### Setup & Run Ingestion
```powershell
# 1. Start PostgreSQL 16 + pgvector
docker compose up -d db

# 2. Create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1  # On Linux/macOS: source .venv/bin/activate

# 3. Install package (with dev dependencies)
pip install -e ".[dev]"

# 4. Configure environment
cp .env.example .env
# Edit .env and set DATABASE_URL (and ANTHROPIC_API_KEY for LLM extraction)

# 5. Apply database migrations
alembic upgrade head

# 6. Run job ingestion (real BAAI/bge-small-en-v1.5 embeddings)
python -m jobpilot.ingestion.cli run --source hn_hiring --limit 500
python -m jobpilot.ingestion.cli run --source remoteok --limit 500
```

### Running Checks & Tests
```powershell
.\scripts\test.ps1 -Target lint         # ruff check + format check
.\scripts\test.ps1 -Target unit         # unit tests (no DB or network)
.\scripts\test.ps1 -Target integration  # Postgres integration tests (requires running DB)
.\scripts\test.ps1 -Target all          # lint + unit + integration
```

---

## Data Sources & Attribution
- **RemoteOK:** Remote job listings are fetched from the [RemoteOK](https://remoteok.com/) public JSON API (`https://remoteok.com/api`). Job cards link directly back to the original RemoteOK postings.
- **Hacker News:** Monthly "Ask HN: Who is hiring?" threads are fetched via the public Algolia HN Search API (`https://hn.algolia.com/api/v1`).

---

## Phased Development Status
- [x] **Phase 0:** Project scaffolding, specifications, architecture documentation.
- [x] **Phase 1:** Foundation & Ingestion (DB models, Alembic migrations, RemoteOK & HN sources, embedding pipeline, CLI).
  - PostgreSQL 16 + pgvector runtime (`vector(384)` HNSW cosine index + generated `tsvector` FTS column with GIN index).
  - Alembic migration `2026_11_20_0001_initial_schema` verified with roundtrip upgrade/downgrade and zero drift (`alembic check`).
  - Multi-source ingestion: RemoteOK public API and Hacker News "Ask HN: Who is hiring?" via Algolia `search_by_date`.
  - HTML normalization, canonical URL deduplication, SHA-256 content hashing, idempotent upserts, and per-source staleness expiry.
  - 38 unit tests + 5 Postgres integration tests (migrations, schema, idempotent pipeline, real `BAAI/bge-small-en-v1.5` vector search, and `ts_rank_cd` FTS sanity).
- [ ] **Phase 2:** Hybrid Retrieval & Eval Harness.
- [ ] **Phase 3:** Agentic Core & Streamlit UI.
- [ ] **Phase 4:** Personalization & Polish.
- [ ] **Phase 5:** Production Containerization & CI/CD.
