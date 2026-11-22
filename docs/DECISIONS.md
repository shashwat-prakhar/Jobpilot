# JobPilot Architecture Decision Log

This document records the architectural and design decisions made throughout development, their context, and their rationale.

---

## ADR 001: Pydantic v2 & Pydantic-Settings for Configuration and Data Contracts
- **Status:** Accepted
- **Context:** The application requires strict type validation, environment variable management, and tool call payload validation.
- **Decision:** Use Pydantic v2 with `pydantic-settings`. All schemas inherit from `BaseModel` with explicit field definitions and type annotations.
- **Consequences:** High serialization/deserialization speed, native JSON Schema generation for Claude tool calling, robust validation.

## ADR 002: Dual PostgreSQL Search Engine (FTS + pgvector)
- **Status:** Accepted
- **Context:** Job matching requires lexical precision (skills, specific company names) and semantic relevance (intent, descriptions).
- **Decision:** Utilize PostgreSQL 16's built-in `tsvector` with `ts_rank_cd` for BM25-style lexical search alongside `pgvector` HNSW index for cosine vector similarity, combined using Reciprocal Rank Fusion (RRF).
- **Consequences:** Eliminates the operational overhead of running Elasticsearch/OpenSearch alongside Postgres while supporting dense vector retrieval.

## ADR 003: Pluggable Embedder & Reranker Interfaces
- **Status:** Accepted
- **Context:** Development and CI need fast/free local execution without API fees, but production might opt for managed embeddings or alternate models.
- **Decision:** Abstract embeddings behind an `Embedder` protocol/base class and reranker behind a `Reranker` protocol. Default to `BAAI/bge-small-en-v1.5` and `cross-encoder/ms-marco-MiniLM-L-6-v2`.
- **Consequences:** Simple unit testing via mocks, local evaluation without cloud dependencies.

## ADR 004: PostgreSQL 16 + pgvector as Sole Runtime Database (SQLite Test-Only for Plain Logic)
- **Status:** Accepted
- **Context:** An earlier design consideration evaluated SQLite as a local fallback database. However, JobPilot relies critically on PostgreSQL-specific features: `vector(384)` with HNSW indexing via pgvector, and generated `tsvector` with `ts_rank_cd` full-text search. SQLite lacks native vector indexing, tsvector indexing, and hybrid search parity, which would lead to split dialect drift and production runtime discrepancies.
- **Decision:** PostgreSQL 16 with pgvector is the ONLY supported runtime and deployment engine. SQLite is strictly prohibited in runtime and production configurations. `DATABASE_URL` is required and must point to a PostgreSQL instance. SQLite is permitted solely inside isolated unit tests for non-vector business logic.
- **Consequences:** Eliminates runtime dialect fragmentation; guarantees full feature fidelity for vector similarity search and full-text search; requires local Docker Postgres for integration testing and acceptance runs.

## ADR 005: Multi-Source Job Ingestion with Untrusted Input Hardening
- **Status:** Accepted
- **Context:** Jobs originate from external public sources (RemoteOK API, Hacker News 'Ask HN: Who is hiring?' threads) which can contain arbitrary user content, prompt injection attempts, or malformed data.
- **Decision:** All incoming job descriptions, titles, and company names are stripped of HTML and treated strictly as untrusted data wrapped in delimiters when processed by LLMs. Ingestion pipelines support idempotency via SHA-256 content hashes (`content_hash`) and automatic staleness expiry.
- **Consequences:** Safe extraction, zero duplicate work on re-runs, and clean multi-source job aggregation.
