"""Unit tests for embedding generation and vector similarity neighbor search."""

import math

import pytest

from jobpilot.config import get_settings
from jobpilot.embeddings.local import (
    MockEmbedder,
    get_embedder,
)


def cosine_similarity(v1: list[float], v2: list[float]) -> float:
    """Compute cosine similarity between two float vectors."""
    dot = sum(a * b for a, b in zip(v1, v2, strict=True))
    norm1 = math.sqrt(sum(a * a for a in v1))
    norm2 = math.sqrt(sum(b * b for b in v2))
    if norm1 == 0.0 or norm2 == 0.0:
        return 0.0
    return dot / (norm1 * norm2)


def test_mock_embedder_dimension_and_normalization() -> None:
    embedder = MockEmbedder(dim=384)
    assert embedder.dimension == 384

    vector = embedder.embed_query("Senior Python Engineer with FastAPI and Kubernetes experience")
    assert len(vector) == 384

    # Vector should be unit normalized (L2 norm ≈ 1.0)
    l2_norm = math.sqrt(sum(x * x for x in vector))
    assert abs(l2_norm - 1.0) < 1e-4


def test_mock_embedder_deterministic() -> None:
    embedder = MockEmbedder(dim=384)
    v1 = embedder.embed_query("Distributed systems architect")
    v2 = embedder.embed_query("Distributed systems architect")
    assert v1 == v2


def test_mock_embedder_query_vs_texts_prefix_difference() -> None:
    """embed_query applies BGE prefix while embed_texts does not, yielding distinct vectors."""
    embedder = MockEmbedder(dim=384)
    sample_text = "Senior Backend Python Developer"

    query_vec = embedder.embed_query(sample_text)
    doc_vec = embedder.embed_texts([sample_text])[0]

    assert query_vec != doc_vec, "embed_query and embed_texts must differ for identical strings"


def test_mock_embedder_call_count_tracking() -> None:
    embedder = MockEmbedder(dim=384)
    assert embedder.call_count == 0
    embedder.embed_query("search query")
    assert embedder.call_count == 1
    embedder.embed_texts(["doc1", "doc2", "doc3"])
    assert embedder.call_count == 4


def test_mock_embedder_refused_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    """Mock embedder must raise RuntimeError when ENV=prod or environment=production."""
    monkeypatch.setenv("ENV", "production")
    get_settings.cache_clear()

    with pytest.raises(RuntimeError, match="strictly forbidden in production"):
        MockEmbedder()

    with pytest.raises(RuntimeError, match="strictly forbidden in production"):
        get_embedder(mock=True)

    monkeypatch.setenv("ENV", "prod")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="strictly forbidden in production"):
        MockEmbedder()


def test_mock_embedder_batch() -> None:
    embedder = MockEmbedder(dim=384)
    texts = ["Job 1", "Job 2", "Job 3"]
    vectors = embedder.embed_texts(texts)
    assert len(vectors) == 3
    for v in vectors:
        assert len(v) == 384


def test_get_embedder_factory() -> None:
    embedder = get_embedder(mock=True)
    assert isinstance(embedder, MockEmbedder)


def test_vector_similarity_nearest_neighbors() -> None:
    """Verify that vector ranking retrieves the closest semantic neighbor."""
    embedder = MockEmbedder(dim=384)

    query = "Senior Python Engineer"
    query_vec = embedder.embed_query(query)

    corpus = [
        ("job_exact", "Senior Python Engineer"),
        ("job_frontend", "React Frontend Developer with CSS expertise"),
        ("job_sales", "Enterprise Sales Executive B2B"),
    ]

    scored_neighbors = []
    for job_id, doc in corpus:
        doc_vec = embedder.embed_query(doc)
        sim = cosine_similarity(query_vec, doc_vec)
        scored_neighbors.append((job_id, sim))

    scored_neighbors.sort(key=lambda x: x[1], reverse=True)

    # Identical query text should have maximum similarity
    top_id, top_score = scored_neighbors[0]
    assert top_id == "job_exact"
    assert top_score > 0.99
