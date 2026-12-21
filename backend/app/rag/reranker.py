"""Reranker interface with Cohere rerank-v5.0-fast + cosine/local fallback (OD-06)."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass

import cohere

from app.core.config import Settings
from app.rag.retriever import RetrievedChunk


@dataclass(frozen=True)
class RerankOutcome:
    chunks: list[RetrievedChunk]
    retrieval_mode: str  # 'cohere_reranked' | 'cosine_fallback' | 'local_hybrid_fallback'
    max_rerank_score: float | None
    max_cosine_score: float
    latency_ms: int
    fallback_triggered: bool
    evidence_sufficient: bool


class Reranker:
    """Sends retrieved candidate passages only; never entire documents (OD-06)."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def rerank(
        self,
        query: str,
        candidates: list[RetrievedChunk],
        used_openai_embeddings: bool,
    ) -> RerankOutcome:
        if not candidates:
            return RerankOutcome(
                chunks=[],
                retrieval_mode="none",
                max_rerank_score=None,
                max_cosine_score=0.0,
                latency_ms=0,
                fallback_triggered=False,
                evidence_sufficient=False,
            )

        t0 = time.perf_counter()
        max_cos = max(c.dense_cosine for c in candidates)

        if self._settings.has_cohere_key:
            try:
                client = cohere.AsyncClientV2(api_key=self._settings.cohere_api_key)
                passages = [c.content_text for c in candidates]
                resp = await asyncio.wait_for(
                    client.rerank(
                        model=self._settings.reranker_model,
                        query=query,
                        documents=passages,
                        top_n=len(passages),
                    ),
                    timeout=self._settings.reranker_timeout_ms / 1000.0,
                )
                reordered: list[RetrievedChunk] = []
                for item in resp.results:
                    chunk = candidates[item.index]
                    chunk.rerank_score = float(item.relevance_score)
                    reordered.append(chunk)
                max_rr = max((c.rerank_score or 0.0) for c in reordered)
                elapsed = int((time.perf_counter() - t0) * 1000)
                return RerankOutcome(
                    chunks=reordered,
                    retrieval_mode="cohere_reranked",
                    max_rerank_score=max_rr,
                    max_cosine_score=max_cos,
                    latency_ms=elapsed,
                    fallback_triggered=False,
                    evidence_sufficient=max_rr >= self._settings.reranker_cutoff,
                )
            except Exception:
                # Timeout or API error -> fall back cleanly to dense cosine cutoff (OD-06).
                pass

        elapsed = int((time.perf_counter() - t0) * 1000)
        if used_openai_embeddings:
            ordered = sorted(candidates, key=lambda c: c.dense_cosine, reverse=True)
            return RerankOutcome(
                chunks=ordered,
                retrieval_mode="cosine_fallback",
                max_rerank_score=None,
                max_cosine_score=max_cos,
                latency_ms=elapsed,
                fallback_triggered=True,
                evidence_sufficient=max_cos >= self._settings.cosine_fallback_cutoff,
            )

        # Offline local demo mode (when neither Cohere nor OpenAI keys are set):
        # require real non-stopword lexical signal so unrelated or missing topics refuse cleanly.
        ordered = sorted(
            candidates,
            key=lambda c: (c.lexical_score, 0.75 * c.lexical_score + 0.25 * c.dense_cosine),
            reverse=True,
        )
        top = ordered[0]
        combined_local = 0.75 * top.lexical_score + 0.25 * top.dense_cosine
        sufficient = top.lexical_score >= 0.14 and combined_local >= 0.14
        return RerankOutcome(
            chunks=ordered,
            retrieval_mode="local_hybrid_fallback",
            max_rerank_score=None,
            max_cosine_score=max_cos,
            latency_ms=elapsed,
            fallback_triggered=True,
            evidence_sufficient=sufficient,
        )
