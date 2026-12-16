"""Embedding providers for hybrid temporal search.

Default production path uses ``sentence-transformers`` (384-d MiniLM) to match
``clauses.embedding Vector(384)``. A deterministic hashing provider is available
for tests and offline fallback when the model package is not installed.
"""

from __future__ import annotations

import hashlib
import math
import re
from abc import ABC, abstractmethod
from typing import Sequence

EMBEDDING_DIM = 384
DEFAULT_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

_WORD_RE = re.compile(r"[a-z0-9]+", re.IGNORECASE)


class EmbeddingProvider(ABC):
    """Minimal embedder interface used by ``TemporalQueryEngine``."""

    dim: int = EMBEDDING_DIM

    @abstractmethod
    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Return one L2-normalized vector per input string."""

    def embed_one(self, text: str) -> list[float]:
        return self.embed([text])[0]


class HashingEmbeddingProvider(EmbeddingProvider):
    """Fast deterministic bag-of-tokens embedder (no model download).

    Useful for unit/integration tests and as a stand-in when
    ``sentence-transformers`` is unavailable. Not semantically meaningful
    beyond coarse lexical overlap.
    """

    def __init__(self, dim: int = EMBEDDING_DIM) -> None:
        self.dim = dim

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [_hash_embed(t, self.dim) for t in texts]


class SentenceTransformerProvider(EmbeddingProvider):
    """Lazy-loaded MiniLM embedder producing 384-d unit vectors."""

    def __init__(self, model_name: str = DEFAULT_MODEL_NAME) -> None:
        self.model_name = model_name
        self.dim = EMBEDDING_DIM
        self._model = None

    def _load(self):
        if self._model is not None:
            return self._model
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:  # pragma: no cover
            raise ImportError(
                "sentence-transformers is required for semantic embeddings; "
                "install with: pip install 'chronos[embed]'"
            ) from exc
        self._model = SentenceTransformer(self.model_name)
        return self._model

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        model = self._load()
        vectors = model.encode(
            list(texts),
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return [list(map(float, row)) for row in vectors]


def get_default_embedder(*, prefer_semantic: bool = True) -> EmbeddingProvider:
    """Prefer sentence-transformers when installed; else hashing fallback."""
    if prefer_semantic:
        try:
            import sentence_transformers  # noqa: F401

            return SentenceTransformerProvider()
        except ImportError:
            pass
    return HashingEmbeddingProvider()


def _hash_embed(text: str, dim: int) -> list[float]:
    vec = [0.0] * dim
    tokens = _WORD_RE.findall(text.lower())
    if not tokens:
        return vec
    for tok in tokens:
        digest = hashlib.sha256(tok.encode("utf-8")).digest()
        # Two index/sign pairs per token for a denser sparse sketch.
        for offset in (0, 8):
            idx = int.from_bytes(digest[offset : offset + 4], "big") % dim
            sign = 1.0 if digest[offset + 4] & 1 else -1.0
            vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [v / norm for v in vec]
    return vec
