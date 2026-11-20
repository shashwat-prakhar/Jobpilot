# JobPilot Architecture & Design

## 1. Overview
JobPilot is an intelligent agentic job-matching system combining:
1. **Automated Ingestion:** Regular fetching, deduplication, content hashing, LLM-based structured extraction, and vector embedding from public sources (e.g., RemoteOK, Hacker News).
2. **Hybrid Retrieval Pipeline:** SQL hard filters, Postgres BM25 (`tsvector`), dense vector retrieval (`pgvector`), Reciprocal Rank Fusion (RRF), Cross-Encoder reranking, and personalized scoring.
3. **Agentic Assistant:** Claude-powered agent with memory (long-term profile, short-term rolling context), tool use, grounded explanations, and SSE streaming.
4. **Evaluation Harness:** Offline golden query set, automated metrics (Recall@10, MRR, nDCG@10), LLM judge for groundedness, and CI regression gates.

## 2. Component Diagram

```mermaid
flowchart TD
    subgraph Client
        UI[Streamlit App]
    end

    subgraph API Layer [FastAPI]
        ChatEndpoint["/chat (SSE)"]
        SearchEndpoint["/search"]
        ProfileEndpoint["/profile & /profile/resume"]
        FeedbackEndpoint["/feedback"]
    end

    subgraph Agent Core
        Loop[Agent Loop]
        Tools[Agent Tools]
        Memory[Profile & Rolling Summary]
    end

    subgraph Retrieval Core
        HardFilters[Hard SQL Constraints]
        BM25Search[PostgreSQL FTS]
        VecSearch[pgvector Cosine Sim]
        Fusion[RRF Fusion]
        Reranker[Cross-Encoder Reranker]
        Scorer[Personalization Scorer]
    end

    subgraph Ingestion Engine
        Sources[RemoteOK / HN Sources]
        Cleaner[Normalizer & Hash]
        Extractor[LLM Extraction]
        BatchEmbed[SentenceTransformer]
    end

    subgraph Storage [PostgreSQL 16]
        JobsTable[(jobs table + pgvector)]
        ProfilesTable[(profiles table)]
        ConversationsTable[(conversations & messages)]
        FeedbackTable[(feedback table)]
    end

    UI --> ChatEndpoint
    ChatEndpoint --> Loop
    Loop --> Tools
    Tools --> SearchEndpoint
    SearchEndpoint --> HardFilters
    HardFilters --> BM25Search & VecSearch
    BM25Search & VecSearch --> Fusion
    Fusion --> Reranker
    Reranker --> Scorer
    Scorer --> Storage
    
    IngestionEngine --> Storage
```

## 3. Data Flow
1. **Ingest:** Raw postings are pulled, cleaned, SHA-256 hashed. Unchanged jobs bump `last_seen_at`. Modified or new jobs are structured via LLM, embedded into 384-dimensional vectors, and upserted.
2. **Search:** Free-form queries (and optionally parsed user profiles) trigger candidate retrieval across BM25 and Vector stores. Results are fused via Reciprocal Rank Fusion ($1 / (60 + \text{rank})$), reranked by the cross-encoder, and adjusted by personal preference weights.
3. **Agent:** The conversational agent executes `search_jobs`, inspects candidates, updates memory (`update_profile`), and outputs grounded rationales.
