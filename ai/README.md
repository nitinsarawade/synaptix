# AI service layer

This directory documents the **AI domain boundary** for Synaptix. It intentionally
contains no Python modules.

## Why the AI pipeline is not a separate service tree

The approved architecture (DOC-03 §3, DOC-04 §3) co-locates the AI pipeline inside
the single FastAPI/Celery backend, because parsing, chunking, embedding, retrieval
and deterministic analytics all share the same Python data structures and the same
PostgreSQL transaction boundary:

| AI capability | Owning package (created by its vertical slice) |
| --- | --- |
| Parsing / OCR adapters | `backend/app/parsers/` |
| Chunking, embedding, retrieval, reranking | `backend/app/rag/` |
| Deterministic analytics (`AnalyticsQuerySpec` → DuckDB) | `backend/app/analytics/` |
| Ingestion, graph and workflow task execution | `backend/app/workers/` |

Creating a separate `ai/` service would contradict DOC-03/DOG-04 and would force a
second database access path and an RPC boundary the specifications do not define.
The assignment's requirement to keep AI code separate from frontend and
infrastructure is satisfied by those backend-internal package boundaries, and by
keeping provider routing configuration out of routers and services.

## Provider decisions still gated

Per the M1 Phase 0 assignment, no provider integration is implemented until these
verification items are closed:

- **TU-04** — approved model availability, pricing and LiteLLM compatibility.
  `gemini-2.5-flash` was deprecated by Google on 2026-12-01 and now auto-routes to
  `gemini-3.5-flash-lite`, so the approved model ID **cannot** be used as written.
  See `docs/provider-verification/TU-04-llm-models.md`.
- **TU-05** — Cohere reranker availability, pricing, privacy and retention.
  See `docs/provider-verification/TU-05-cohere-rerank.md`.
- **TU-01** — Auth0 plan, entitlements, region and privacy (not an AI provider,
  but equally gating for any authenticated AI surface).

No model ID, provider SDK or routing rule is committed to this repository until the
owner records those decisions. This avoids embedding an architecture change in a
foundation commit.
