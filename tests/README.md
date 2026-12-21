# Cross-cutting tests

This directory holds tests that span more than one application, as defined by
DOC-09 §5:

| Path | Purpose | Status |
| --- | --- | --- |
| `fixtures/` | Shared sample pack for ingestion, RAG evaluation and security suites | Empty by design in Phase 0 |
| `e2e/` | Playwright end-to-end flows (upload → chat → inspector → export) | Arrives with Phase 1 |
| `performance/` | k6 load and ingestion benchmarks | Arrives with Phase 4 |

Backend-only suites live in `backend/tests/` (`unit`, `integration`, `security`)
because they run against the backend's own pytest configuration. Frontend unit
tests stay in `frontend/`. This split keeps each toolchain's configuration in the
package it belongs to and avoids a second pytest root.

## Fixture pack (DOC-09 §5)

The approved sample pack is:

1. `academic_paper_digital.pdf`
2. `noisy_scanned_contract.pdf`
3. `financial_report_multisheet.xlsx`
4. `messy_customer_data.csv`
5. `adversarial_prompt_injection.pdf`

No dummy file is committed in their place. They are added when the ingestion
pipeline they validate exists.
