"""Embedding provider interface locked to OpenAI text-embedding-3-small (1536d — OD-01, TU-02)."""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass

import structlog
from openai import AsyncOpenAI

from app.core.config import Settings

_logger = structlog.get_logger(__name__)
_TOKEN_RE = re.compile(r"[a-z0-9]{2,}")


@dataclass(frozen=True)
class EmbeddingBatchResult:
    vectors: list[list[float]]
    model_used: str
    mode: str  # 'openai_api' | 'local_hash_fallback'


def _deterministic_1536_vector(text: str, dims: int = 1536) -> list[float]:
    """Generate unit-normalized 1536-dim sparse-projected vector when OPENAI_API_KEY is absent."""
    vec = [0.0] * dims
    tokens = _TOKEN_RE.findall(text.lower())
    if not tokens:
        vec[0] = 1.0
        return vec
    for tok in tokens:
        digest = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "big") % dims
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign
        # Also hash word bigrams? Unigram + char trigram blend strengthens lexical geometry.
        if len(tok) >= 4:
            for pos in range(len(tok) - 2):
                tri = tok[pos : pos + 3]
                td = hashlib.blake2b(tri.encode("utf-8"), digest_size=4).digest()
                tidx = int.from_bytes(td, "big") % dims
                vec[tidx] += 0.35
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [round(v / norm, 6) for v in vec]


class Embedder:
    """Enforces OD-01 model/dimension compatibility across indexing and querying."""

    def __init__(self, settings: Settings) -> None:
        if settings.embedding_dimensions != 1536:
            raise ValueError(
                f"Configured embedding_dimensions={settings.embedding_dimensions} "
                "does not match document_chunks.embedding vector(1536) (OD-01 / TU-02)."
            )
        self._settings = settings

    async def embed_texts(self, texts: list[str]) -> EmbeddingBatchResult:
        if not texts:
            return EmbeddingBatchResult(
                vectors=[], model_used=self._settings.embedding_model, mode="empty"
            )
        if self._settings.has_openai_key:
            try:
                client = AsyncOpenAI(api_key=self._settings.openai_api_key, timeout=15.0)
                resp = await client.embeddings.create(
                    model=self._settings.embedding_model,
                    input=texts,
                    dimensions=self._settings.embedding_dimensions,
                )
                ordered = [
                    list(item.embedding) for item in sorted(resp.data, key=lambda x: x.index)
                ]
                return EmbeddingBatchResult(
                    vectors=ordered,
                    model_used=self._settings.embedding_model,
                    mode="openai_api",
                )
            except Exception as exc:
                _logger.warning("rag.embedder.openai_failed_fallback", error=str(exc))
        vectors = [
            _deterministic_1536_vector(t, self._settings.embedding_dimensions) for t in texts
        ]
        return EmbeddingBatchResult(
            vectors=vectors,
            model_used=f"{self._settings.embedding_model}:local-fallback",
            mode="local_hash_fallback",
        )
