# Provider verification records (TU-01, TU-04, TU-05)

## Method

- Facts were read from **official provider documentation** on **2026-12-03**.
- Each record separates `VERIFIED` (quoted/observed on an official page, with URL),
  `UNVERIFIED` (assumed, derived, or only found on third-party pages) and
  `BLOCKED` (cannot be established without an owner decision, a sales contact or a
  real account).
- **No account was created, no subscription purchased, no service provisioned and
  no credential used.** Nothing in this repository calls a provider API.
- Prices change frequently. Every number below is a snapshot and must be
  re-verified before a provider is wired into code.

## Status summary

| Item | Scope | Status | Blocker for Phase 1 |
| --- | --- | --- | --- |
| **TU-01** | Auth0 plan, pricing, entitlements, privacy, region | **OPEN — decision required** | Yes, for any authenticated endpoint |
| **TU-04** | Gemini + OpenAI model availability, pricing, LiteLLM compatibility | **BLOCKED — approved model retired** | Yes, for embedding and generation |
| **TU-05** | Cohere reranker availability, pricing, privacy, evaluation | **OPEN — pricing and model ID unconfirmed** | Yes, for reranked retrieval |

## Why this matters for M1 Phase 0

Phase 0 deliberately contains **no provider client code, no model IDs and no API
keys**. Wiring a provider before these records close would silently convert an
unresolved owner decision into an architecture change — exactly what the
engineering rules forbid.

## Cross-cutting observation

All three providers process document content or credentials. Before any provider
is enabled, the owner must record a data-processing position for each (region,
retention window, training use, subprocessors, DPA). Those facts are collected
here; the decision is not the agent's to make.
