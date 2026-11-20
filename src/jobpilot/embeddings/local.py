"""Local SentenceTransformer and deterministic mock embedder implementations."""

import hashlib
import math
from typing import Any

from jobpilot.config import get_settings
from jobpilot.embeddings.base import Embedder
from jobpilot.logging import get_logger

logger = get_logger(__name__)


class MockEmbedder(Embedder):
    """Deterministic, zero-download embedder for unit tests and offline development."""

    def __init__(self, dim: int = 384) -> None:
        self._dim = dim

    @property
    def dimension(self) -> int:
        return self._dim

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_query(t) for t in texts]

    def embed_query(self, query: str) -> list[float]:
        # Generate a deterministic, normalized vector from sha256 hash of text
        h = hashlib.sha256(query.encode("utf-8")).digest()
        # Seed values from hash bytes
        raw_vals: list[float] = []
        for i in range(self._dim):
            byte_val = h[i % len(h)]
            raw_vals.append(math.sin(byte_val + i))

        # L2 normalize
        norm = math.sqrt(sum(x * x for x in raw_vals)) or 1.0
        return [x / norm for x in raw_vals]


class SentenceTransformerEmbedder(Embedder):
    """Local SentenceTransformer embedding model."""

    def __init__(self, model_name: str | None = None) -> None:
        settings = get_settings()
        self.model_name = model_name or settings.embedding_model_name
        self._model: Any = None
        self._dim = settings.embedding_dim

    def _load_model(self) -> Any:
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer

                logger.info("loading_sentence_transformer_model", model=self.model_name)
                self._model = SentenceTransformer(self.model_name)
            except ImportError as err:
                raise ImportError(
                    "sentence-transformers is required for local embeddings. "
                    "Install with: pip install sentence-transformers"
                ) from err
        return self._model

    @property
    def dimension(self) -> int:
        return self._dim

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        model = self._load_model()
        embeddings = model.encode(texts, normalize_embeddings=True)
        return embeddings.tolist()

    def embed_query(self, query: str) -> list[float]:
        model = self._load_model()
        embedding = model.encode(query, normalize_embeddings=True)
        return embedding.tolist()


def get_embedder(mock: bool = False) -> Embedder:
    """Factory returning configured embedder instance."""
    if mock:
        return MockEmbedder()
    return SentenceTransformerEmbedder()
