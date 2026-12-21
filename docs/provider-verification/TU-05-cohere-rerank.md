# TU-05 — Cohere reranker availability, pricing, privacy and evaluation

**Status: OPEN — reranker model ID and commercial price are unconfirmed.**
Snapshot date: **2026-12-03**. No Cohere account exists; no key is used.

Approved baseline: "approved Cohere reranker" (assignment §3); DOC-01 DR-08
mentions "Cohere Rerank v3"; DOC-03 §5 describes an optional cross-encoder rerank
to top-N=8 after Reciprocal Rank Fusion.

---

## 1. Available rerank models — VERIFIED

Sources: <https://docs.cohere.com/docs/models>, <https://docs.cohere.com/docs/rerank>,
<https://docs.cohere.com/docs/reranking-best-practices> (read 2026-12-03).

| Model ID | Generation | Context | Note |
| --- | --- | --- | --- |
| `rerank-v5.0-pro` | Rerank 5 | 32k | Cohere's recommendation for new projects |
| `rerank-v5.0-fast` | Rerank 5 | 32k | Lower latency counterpart |
| `rerank-v4.0-pro` | Rerank 4.0 | 32k | "Previous generation", superseded by v5 |
| `rerank-v4.0-fast` | Rerank 4.0 | 32k | Superseded by v5 |
| **`rerank-v3.5`** | Rerank 3.5 | **4k** | Newest of the approved v3 series; multilingual |
| `rerank-english-v3.0` | Rerank 3.0 | 4k | English only |
| `rerank-multilingual-v3.0` | Rerank 3.0 | 4k | Multilingual |

**Interpretation:** "Cohere Rerank v3" maps to `rerank-v3.5`, which is available
but two generations behind and limited to a 4k-per-document context. For Synaptix
chunks (DOC-03 §4 uses ~500-token chunks) 4k is sufficient; the decision is
therefore about model quality versus recency, not a hard technical limit.

**UNVERIFIED:** whether Cohere intends to retire the v3 series. No deprecation date
for `rerank-v3.5` was found on the pages read.

**Owner decision required:** confirm `rerank-v3.5` (matches the approved "v3"
wording) or approve a newer generation (`rerank-v5.0-pro`). The reranker ID must be
recorded before `app/rag/reranker.py` is written.

## 2. Pricing — UNVERIFIED (not published on the current pricing page)

- Cohere's pricing page (<https://cohere.com/pricing>) now presents enterprise and
  Model Vault GPU pricing; **it no longer publishes a per-1,000-search Rerank
  price**. No self-serve Rerank price could be verified from official sources.
- **VERIFIED billing definition** (FAQ on the same page): *"A single search unit is
  defined as one query with up to 100 documents to be ranked. If any document
  exceeds 500 tokens (including the search query), it is automatically split into
  multiple chunks. Each chunk is treated as an individual document and counts
  toward the total number of documents ranked."*
  This is materially important: with ~500-token chunks, a naive top-40 rerank can
  already cross the 500-token split threshold and be billed as more than one
  search unit.
- **BLOCKED:** the actual unit price requires Cohere sales contact or a signed-in
  billing page. It cannot be established from public documentation at this
  snapshot, and it must not be guessed.

**Cost model implication (arithmetic, not a quote):** reranking is billed per
query/search-unit rather than per token, so cost scales with *queries × rerank
depth*, not corpus size. A top-40 → top-8 design therefore has a predictable
per-query cost once the unit price is known.

## 3. Rate limits and key types — VERIFIED

Source: <https://docs.cohere.com/docs/rate-limits> and
<https://docs.cohere.com/docs/cohere-faqs>.

| Key type | Rerank limit |
| --- | --- |
| Trial (free) | 10 requests per minute; trial keys are **not permitted for production or commercial use** and are further capped at 1,000 API calls per month |
| Production | Much higher throughput (documented at 1,000 calls/min for production endpoints) |

**Consequence:** local development can use a trial key, but the exhibition/demo
environment needs a production key — a procurement step, not a code change.

## 4. Privacy and retention — PARTIALLY VERIFIED

Source: <https://cohere.com/enterprise-data-commitments> (last updated 2025-12-05)
and <https://cohere.com/privacy>.

- **VERIFIED (SaaS platform):** logged prompts and generations are **automatically
  deleted after 30 days**, unless required for legal compliance, contract terms, or
  flagged for abuse; common personal-information types are filtered/stripped before
  being made available for review.
- **VERIFIED:** on private deployments and third-party cloud AI platforms, Cohere
  does not receive customer inputs or outputs at all.
- **VERIFIED:** for Enterprise Users, retention of inputs and outputs on the
  platform is generally 30 days.
- **UNVERIFIED / wording risk:** the published policy speaks of "prompts and
  generations". Whether **rerank query + document text** falls under the same 30-day
  deletion commitment is not stated explicitly. This must be confirmed in writing
  before client documents are sent to the hosted reranker.

## 5. Evaluation requirement (not performed)

DOC-09 requires retrieval quality gates (Recall@8 ≥ 0.85, Citation Correctness
≥ 0.95) and the architecture defines reranking as an optional stage after RRF.
**No evaluation was run** — it needs an ingested corpus, embeddings and an approved
reranker, none of which exist in Phase 0. The evaluation belongs to
`EVAL-01` in the WBS.

Recommended measurement when it runs: rerank on/off at top-40 → top-8, measuring
Recall@8, nDCG@10 and added latency, with cost per 1,000 queries derived from the
verified search-unit definition.

## 6. Decision needed from the owner

1. Reranker **model ID**: `rerank-v3.5` (approved v3 wording) or `rerank-v5.0-pro`.
2. **Commercial unit price** and budget approval (sales contact required).
3. **Privacy confirmation** that rerank inputs follow the 30-day deletion
   commitment, or a private-deployment alternative.
4. **Key type** for the demo environment (production key required).

## 7. What Phase 0 did and did not do

- **Did:** record availability, billing definition, rate limits, retention posture
  and the open questions; leave `COHERE_API_KEY` empty in `.env.example`.
- **Did not:** create an account, obtain a key, install the Cohere SDK, or write a
  reranker. `app/rag/reranker.py` is not created in Phase 0.
