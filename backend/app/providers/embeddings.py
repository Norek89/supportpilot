"""Text embeddings behind ``EmbeddingProvider`` (ADR 0004).

Production: self-hosted BAAI/bge-m3 served by Hugging Face text-embeddings-inference (TEI).
Tests/CI: a deterministic hashing embedder with the same dimension, so similar texts still
produce similar vectors and retrieval can be tested without the model.
"""

import hashlib
import math
import re
from typing import Protocol

import httpx

EMBEDDING_DIMENSIONS = 1024  # bge-m3; fixed in the database schema (vector(1024))
_BATCH = 32


class EmbeddingError(Exception):
    pass


class EmbeddingProvider(Protocol):
    model_name: str

    async def embed(self, texts: list[str]) -> list[list[float]]: ...


class TEIEmbeddingProvider:
    def __init__(self, base_url: str, model_name: str, timeout: float = 60.0) -> None:
        self.model_name = model_name
        self._client = httpx.AsyncClient(base_url=base_url.rstrip("/"), timeout=timeout)

    async def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), _BATCH):
            batch = texts[start : start + _BATCH]
            try:
                response = await self._client.post(
                    "/embed", json={"inputs": batch, "normalize": True, "truncate": True}
                )
                response.raise_for_status()
            except httpx.HTTPError as exc:
                raise EmbeddingError(f"embedding service failed: {type(exc).__name__}") from exc
            result = response.json()
            if len(result) != len(batch) or any(len(v) != EMBEDDING_DIMENSIONS for v in result):
                raise EmbeddingError("embedding service returned unexpected dimensions")
            vectors.extend(result)
        return vectors

    async def aclose(self) -> None:
        await self._client.aclose()


_WORD = re.compile(r"\w+", re.UNICODE)


class FakeEmbeddingProvider:
    """Bag-of-words + character trigram hashing, L2-normalised. Deterministic."""

    model_name = "fake-hashing-v1"

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(text) for text in texts]

    @staticmethod
    def _vector(text: str) -> list[float]:
        vector = [0.0] * EMBEDDING_DIMENSIONS
        words = [w.lower() for w in _WORD.findall(text)]
        features = words + [w[i : i + 3] for w in words for i in range(max(len(w) - 2, 1))]
        for feature in features:
            digest = hashlib.blake2b(feature.encode(), digest_size=8).digest()
            index = int.from_bytes(digest[:4], "big") % EMBEDDING_DIMENSIONS
            vector[index] += 1.0 if digest[4] % 2 else -1.0
        norm = math.sqrt(sum(v * v for v in vector)) or 1.0
        return [v / norm for v in vector]
