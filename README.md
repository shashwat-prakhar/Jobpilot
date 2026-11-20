# JobPilot

> **JobPilot** is an agentic job-matching assistant combining hybrid semantic search, cross-encoder reranking, transparent personalization, and Claude-powered conversational tool use.

---

## Features
- **Automated Multi-Source Ingestion:** Continuous fetching (RemoteOK, HN "Who is hiring"), deduplication via content hashes, LLM structured extraction, batch embedding, and stale job expiry.
- **Hybrid Retrieval Pipeline:** SQL hard constraints + PostgreSQL BM25 FTS (`tsvector`) + pgvector cosine similarity + Reciprocal Rank Fusion (RRF) + Cross-Encoder reranking.
- **Transparent Personalization:** Dynamic scoring adjustments based on user profile skills, target titles, excluded industries, and feedback signals (like/dislike/applied).
- **Agentic Chat with Memory:** Claude agent equipped with validated tools (`search_jobs`, `get_job_details`, `compare_jobs`, `update_profile`, `save_feedback`, `skill_gap`), persistent profile memory, and rolling conversational summary.
- **Evaluation Harness & CI Gate:** ~50 golden queries, standard metrics (Recall@10, MRR, nDCG@10), LLM-judge for groundedness, ablation benchmarking, and automated regression blocking.

---

## Quickstart

### Prerequisites
- Python 3.11+
- PostgreSQL 16 with pgvector extension (or Docker)

### Installation
```bash
# Clone the repository
git clone https://github.com/your-username/jobpilot.git
cd jobpilot

# Set up virtual environment
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\Activate.ps1

# Install dependencies
pip install -e ".[dev]"

# Configure environment
cp .env.example .env
```

---

## Phased Development Status
- [x] **Phase 0:** Project scaffolding, specifications, architecture documentation.
- [x] **Phase 1:** Foundation & Ingestion (DB models, Alembic migrations, RemoteOK & HN sources, embedding pipeline, CLI).
  - SQLAlchemy 2.0 models with `pgvector` support and SQLite compatibility layer for fast unit tests.
  - Complete Alembic migration `2026_11_20_0001_initial_schema`.
  - Multi-source ingestion: RemoteOK public API and Hacker News "Who is hiring?" via Algolia search API.
  - HTML normalization, canonical URL deduplication, and deterministic SHA-256 content hashing.
  - Structured extraction fallback mechanism and deterministic mock embedder for offline testing.
  - Comprehensive unit test suite (21 unit tests) covering models, repos, hashing, sources, embeddings, and migrations.
- [ ] **Phase 2:** Hybrid Retrieval & Eval Harness.
- [ ] **Phase 3:** Agentic Core & Streamlit UI.
- [ ] **Phase 4:** Personalization & Polish.
- [ ] **Phase 5:** Production Containerization & CI/CD.
