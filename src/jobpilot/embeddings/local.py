"""Local SentenceTransformer and deterministic mock embedder implementations."""

import hashlib
import math
from typing import Any

from jobpilot.config import get_settings
from jobpilot.embeddings.base import Embedder
from jobpilot.logging import get_logger

logger = get_logger(__name__)

BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


class MockEmbedder(Embedder):
    """Deterministic, zero-download embedder for unit tests and offline development.

    Strictly refused in production runtime (ENV=prod).
    """

    def __init__(self, dim: int = 384) -> None:
        settings = get_settings()
        if settings.is_production:
            raise RuntimeError("MockEmbedder is strictly forbidden in production (ENV=prod).")
        self._dim = dim
        self.call_count = 0

    @property
    def dimension(self) -> int:
        return self._dim

    def _embed_raw(self, text: str) -> list[float]:
        # Generate a deterministic, normalized vector from sha256 hash of text
        h = hashlib.sha256(text.encode("utf-8")).digest()
        raw_vals: list[float] = []
        for i in range(self._dim):
            byte_val = h[i % len(h)]
            raw_vals.append(math.sin(byte_val + i))

        # L2 normalize
        norm = math.sqrt(sum(x * x for x in raw_vals)) or 1.0
        return [x / norm for x in raw_vals]

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        self.call_count += len(texts)
        return [self._embed_raw(t) for t in texts]

    def embed_query(self, query: str) -> list[float]:
        self.call_count += 1
        # BGE models apply a query instruction prefix; documents/passages do not.
        prefixed_query = f"{BGE_QUERY_PREFIX}{query}"
        return self._embed_raw(prefixed_query)


class SentenceTransformerEmbedder(Embedder):
    """Local SentenceTransformer embedding model using BAAI/bge-small-en-v1.5."""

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
        prefixed_query = f"{BGE_QUERY_PREFIX}{query}"
        embedding = model.encode(prefixed_query, normalize_embeddings=True)
        return embedding.tolist()


def get_embedder(mock: bool = False) -> Embedder:
    """Factory returning configured embedder instance."""
    settings = get_settings()
    use_mock = mock or settings.embedder_mode == "mock"
    if use_mock:
        if settings.is_production:
            raise RuntimeError("MockEmbedder is strictly forbidden in production (ENV=prod).")
        return MockEmbedder()
    return SentenceTransformerEmbedder()
