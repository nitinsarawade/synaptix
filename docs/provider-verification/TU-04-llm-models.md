# TU-04 — Gemini and OpenAI model availability, pricing and LiteLLM compatibility

**Status: BLOCKED — the approved generation model has been retired by the provider.**
Snapshot date: **2026-12-03**. No account exists, no key is used, no API was called.

Approved baseline (assignment §3): embeddings `text-embedding-3-small` at 1536
dimensions; generation via LiteLLM with "approved Gemini and OpenAI model
choices". The supplied masters name `gemini-2.5-flash` and `gpt-4o-mini`
(DOC-01 DR-08) and `gemini-2.5-flash` (DOC-03 §9, DOC-09 scope table).

---

## 1. BLOCKER — `gemini-2.5-flash` is deprecated and no longer serves that model

**VERIFIED** on Google's official pages:

- <https://ai.google.dev/gemini-api/docs/deprecations> — `gemini-2.5-flash` is
  listed as deprecated; the page states that API requests to `gemini-2.5-flash`
  automatically route to the replacement model `gemini-3.5-flash-lite`, at Gemini
  3.5 Flash-Lite rates, and that the ID is no longer selectable in Google AI Studio.
- <https://ai.google.dev/gemini-api/docs/changelog> — release note dated
  **2026-11-19**, with the routing taking effect **2026-12-01**; the same note lists
  breaking changes (function calling and `thought_signature` validation,
  `thinking_level` replacing `thinking_budget`, removed sampling parameters and
  prefilled model turns).
- Google Cloud's model page for Gemini 2.5 Flash records a **2026-10-20**
  retirement on the Vertex AI side
  (<https://cloud.google.com/gemini-enterprise-agent-platform/models/gemini/2-5-flash>).

**Consequence for Synaptix:** pinning `gemini-2.5-flash` would make every prompt
silently execute on a different model (3.5 Flash-Lite), at different rates, with
different request parameters — a violation of "do not silently change model IDs"
and a correctness risk for structured `AnalyticsQuerySpec` output.

**This cannot be resolved by the implementation agent.** It requires an approved
TU-04 amendment naming the replacement model. Options for the owner:

| Option | Note |
| --- | --- |
| **A. Adopt `gemini-3.5-flash-lite`** | Google's documented replacement for 2.5 Flash; matches current routing. Pricing for 3.5 Flash-Lite must be re-verified before approval. |
| **B. Adopt `gemini-2.5-flash-lite`** | This ID is *not* deprecated, but Google's models page notes access to 2.5 models is limited to accounts that have actively used them; that restriction makes it risky for a new project. |
| **C. Route generation to the OpenAI model** | Requires the OpenAI chat model to be identified first (see §3). |

## 2. Gemini 2.5 Flash facts, recorded for completeness — VERIFIED

Source: <https://ai.google.dev/gemini-api/docs/pricing> and
<https://ai.google.dev/gemini-api/docs/models/gemini-2.5-flash> (read 2026-12-03).

| Property | Value |
| --- | --- |
| Model ID | `gemini-2.5-flash` (deprecated; routes to `gemini-3.5-flash-lite`) |
| Input / output limit | 1,048,576 input tokens / 65,536 output tokens |
| Paid tier price | $0.30 per 1M input tokens; $2.50 per 1M output tokens (incl. thinking) |
| Context caching | $0.03 per 1M cached tokens; $1.00 per 1M tokens per hour storage |
| Free tier | Available, but Google labels free-tier data "Used to improve our products: Yes"; paid tier is "No" |
| Capabilities relevant to Synaptix | Structured outputs, function calling, caching, thinking, 1M context |

**Privacy consequence:** the free tier permits Google to use inputs to improve its
products. For document intelligence over private client documents, the **paid
tier** is the defensible option even if the free tier is technically usable.

## 3. OpenAI models

### 3.1 Embeddings — VERIFIED

- **`text-embedding-3-small`**: default **1536 dimensions**; maximum input 8192
  tokens; MTEB ~62.3%. Source:
  <https://developers.openai.com/api/docs/guides/embeddings>.
- **Price:** $0.02 per 1M input tokens (batch $0.01).
  Source: <https://developers.openai.com/api/docs/models/text-embedding-3-small>.
- This matches the approved 1536-dimension contract used by `document_chunks.embedding`
  in DOC-06.

### 3.2 Generation model — UNVERIFIED / UNDOCUMENTED

The supplied material names **`gpt-4o-mini`** (DOC-01 DR-08) and **`gpt-4o`**
(DOC-09 decision table), which disagree with each other, and the assignment refers
only to "approved Gemini and OpenAI model choices". **No single approved OpenAI
chat model ID is recorded.** This is a required clarification, not an assumption
the agent may make. No pricing is recorded here because it would depend on the
model chosen.

Related, unresolved: `gpt-4o-mini` and `gpt-4o` are older models whose lifecycle
status was **not** verified in this snapshot. If the owner intends one of them, its
current availability must be checked before approval.

## 4. LiteLLM compatibility — VERIFIED (documentation level only)

- LiteLLM documents the Google AI Studio provider with model name
  `gemini/gemini-2.5-flash`, context window 1,048,576 and max output 65,536
  (<https://models.litellm.ai/models/gemini-2.5-flash>); the same catalogue entry
  records the **2026-12-01 deprecation**, consistent with Google's announcement.
- LiteLLM documents `text-embedding-3-small` through `litellm.embedding()` and
  supports the `dimensions` parameter for text-embedding-3 models
  (<https://docs.litellm.ai/docs/embedding/supported_embedding>).
- **UNVERIFIED:** that LiteLLM's routing translates the new Gemini 3.5 request
  parameters (`thinking_level` instead of `thinking_budget`, removed sampling
  parameters) correctly for the replacement model. This must be tested with a real
  key once a model is approved; it cannot be validated without credentials.

## 5. Decision needed from the owner

1. Approve a **generation model ID** (option A, B or C in §1) and record it as a
   TU-04 amendment.
2. Approve the **OpenAI chat model ID** if an OpenAI generation fallback is
   required, ending the `gpt-4o-mini` vs `gpt-4o` ambiguity.
3. Confirm the **paid tier** requirement on privacy grounds (no free-tier training).
4. Confirm the **embedding contract** (1536 dims, `text-embedding-3-small`) — this
   one is consistent across DR-08 and the assignment.

**Note on a document inconsistency:** DOC-06 §3 mentions "text-embedding-3-large
or text-embedding-ada-002 compatibility per DR-08", which contradicts DR-08 and the
approved baseline (3-small / 1536). The 1536-dimension column is compatible with
3-small (default 1536) but *not* with 3-large (3072). Recorded in the handoff
report §4; no schema was created in Phase 0, so nothing needs migrating yet.

## 6. What Phase 0 did and did not do

- **Did:** record the model facts and the retirement blocker; leave `OPENAI_API_KEY`
  / `GEMINI_API_KEY` as empty placeholders; document that no model ID is pinned.
- **Did not:** install a provider SDK, define a LiteLLM config, create a key, or
  call any endpoint.
