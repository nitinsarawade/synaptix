# Requirement Traceability Matrix

**Source specification:** `Synaptix_Final_Product_Completion_and_Release_Handoff.docx` (Milestones A–F) with earlier Product Direction v1.0.
**Baseline date:** 2026-12-20.
**Scope of the latest increment:** Milestone E (four themes) and Milestone B (Business Policy Centre and Business-mode grounding), building on Milestone A P0 foundation.

**Status legend**
- **Implemented** — code exists and automated checks covering the backend/API behavior passed. UI is build-verified unless the note says it was reviewed in a browser.
- **Partial** — useful parts exist, but one or more specified behaviors are missing or unverified.
- **Not started** — no dedicated implementation yet.

## 1. Milestone A — Audit and Close P0

| ID | Requirement | Status | Implementation / Evidence | Remaining / Verification limits |
|---|---|---|---|---|
| A1 | Private-by-default ACL enforced at runtime across listing, retrieval, citations, downloads, sharing, datasets, compare, workflows, exports, dashboard counts | Implemented | `backend/app/services/access_service.py`, `backend/app/api/v1/access.py`, migration `0003_document_access_control.py`; `tests/security/test_document_acl.py` passes within `pytest` 27 passed | SQLite test runtime; PostgreSQL RLS generated offline only, not run live |
| A2 | Structured response rendering (Markdown, tables, citations, mobile table scroll, streaming) | Implemented | `frontend/src/components/MarkdownAnswer.tsx` (per-call inline regex fix prevents render hang); copy/export controls in assistant page | Node server-render smoke check passed (10 blocks, 4,529 chars, 27 ms); full manual browser review of streaming/copy/export/mobile tables not completed this increment |
| A3 | Browser workflows verified and stable | Partial | Sharing panel and library badges were verified in a browser in a previous increment; Policy Centre and theme UI compile cleanly | Assistant and new pages were interrupted/stale in preview attempts; complete browser QA still needed |
| A4 | P0 migration and RLS coverage | Implemented | Migrations `0001–0005`; Alembic offline DDL clean through `0005` | Live PostgreSQL 16 + pgvector runtime RLS not provisioned locally |
| A5 | Handoff and status documentation | Implemented | Maintained documentation in `README.md` and `docs/`; archived superseded root handoff reports outside the source folder | Keep updated as Milestones C/D/F land |

## 2. Milestone B — Business Intelligence

| ID | Requirement | Status | Implementation / Evidence | Remaining / Verification limits |
|---|---|---|---|---|
| B1 | Policy collections (create/list/delete, workspace-scoped unique names) | Implemented | `policy_collections` model/table, `/workspaces/{ws}/policy-collections` routes, Policy Centre sidebar UI | No drag/reorder or nested collections required |
| B2 | Designated policy owner and approver roles | Implemented | `owner_user_id`, `approver_user_id` on `business_policies`; edit = owner/creator/workspace admin; approve/return = approver or workspace admin | Single approver per policy; multi-approver chain not implemented |
| B3 | Lifecycle: Draft → Under Review → Approved → Published → Superseded / Withdrawn | Implemented | `POST /policies/{id}/transition` with `submit`, `return_to_draft`, `approve`, `publish`, `supersede`, `withdraw`; enforced in `policy_service.py` + transition route; audit events | No email/in-app notifications |
| B4 | Immutable version snapshots from source documents | Implemented | `policy_versions` table; adding a version copies source document/version reference, label, summary and dates; policy returns to `draft`; publish supersedes prior published version | Versions reference document text rather than storing duplicated content snapshots |
| B5 | Version history and version comparison | Implemented | `GET/POST /policies/{id}/versions`; `GET /policies/{id}/versions/compare` line diff with access re-check on both source documents; Policy Centre version list and diff viewer | Diff is line-based |
| B6 | Effective/expiry dates and Business-mode grounding on published effective policies | Implemented | Effective window `effective_date <= today <= expiry_date`; `business_policy_document_ids` intersects published effective policies with readable source documents; `SendMessageRequest.mode="business"` in `chat.py` | Timezone uses UTC date |
| B7 | Separate general-knowledge mode in Assistant | Implemented | `mode="general"` uses empty document scope; answer-mode selector in assistant UI; telemetry `answer_mode` | UI mode selector passed build/typecheck; manual browser check pending |
| B8 | Employee workspace and policy-owner workspace | Partial | Workspace members (viewer/editor) can list/read policies whose source they can read and ask in Business mode; owners/admins/designated approvers get lifecycle actions in Policy Centre | No separate role-specific dashboards, notifications or policy request forms |
| B9 | Reporting for policies | Partial | `GET /policies/summary` with total, by_status, published_effective, expiring_soon (30-day cutoff), missing_approver, collections; summary cards on Policy Centre | No trend charts, approval SLA reports, CSV policy report export or cross-workspace reporting |
| B10 | Policy audit trail | Implemented (backend) | `policy.*` audit events recorded for collection/policy/version/lifecycle operations | No admin audit-log viewer UI |
| B11 | Automated tests for policy lifecycle, permissions, versioning and Business mode | Implemented | `backend/tests/security/test_policy_lifecycle.py` passed (collections, role refusal, draft abstention, auto mode, approval, publish, Business answer from v1 only, expiry exclusion, draft rollback, version history, diff, access redaction) | PostgreSQL-specific behavior not tested live |

## 3. Milestone C — Research Intelligence

| ID | Requirement | Status | Implementation / Evidence | Remaining |
|---|---|---|---|---|
| C1 | Research projects container | Not started | — | Project model/API/UI |
| C2 | Writing modes: Preserve My Words, Edit Only What I Ask, Suggest Improvements, Draft From My Instructions | Not started | — | Mode-aware writing service/UI |
| C3 | Academic editor: accept/reject suggestions, preserve original, save revisions, export | Not started | — | Suggestion model, revision store, editor UI |
| C4 | Researcher preferences (style, citations, terminology, rewrite rules, project instructions) | Not started | — | Preference storage and prompt application |
| C5 | Research integrity labelling (source-backed, researcher-provided, AI suggestion, unresolved) | Not started | Existing citations label source-backed facts only | Explicit integrity label taxonomy in writing output |
| C6 | Paper analysis view | Partial | Document summaries, insights/extraction and cited Assistant answers exist for single documents | Dedicated structured paper analysis workflow (objectives/methods/findings/limitations) |
| C7 | Cross-paper comparison and synthesis | Partial | Cross-document comparison exists (`/compare`, backend `compare` API) and RAG eval has a comparison case | Multi-paper synthesis workspace with themes/agreements/conflicts |
| C8 | References: extraction and formatting/validation (APA/IEEE/MLA) | Not started | — | Reference parser/validator and UI |

## 4. Milestone D — Diagrams, Charts and Reports

| ID | Requirement | Status | Implementation / Evidence | Remaining |
|---|---|---|---|---|
| D1 | Editable diagram studio from source material with save/export | Not started | — | Diagram model, generator/editor, export |
| D2 | Interactive charts (bar, line, area, pie, scatter and more) | Partial | ECharts Data Studio with schema-allowlisted DuckDB analytics, drill-down, filters, zoom, PNG/CSV export, theme-aware palettes | Additional chart types such as box plot and heatmap |
| D3 | Reports and exports | Partial | PDF/Markdown exports (`/exports`), conversation Markdown export, CSV/PNG chart export, workflow reports | Configurable multi-document report builder and policy compliance report export |

## 5. Milestone E — Four Themes

| ID | Requirement | Status | Implementation / Evidence | Remaining / Verification limits |
|---|---|---|---|---|
| E1 | Four themes: Royal Silver (default), Midnight Azure, Forest Sage, Warm Sandstone | Implemented | `frontend/src/lib/theme.tsx`, `frontend/src/app/globals.css` (eight palette blocks), `THEME_OPTIONS` metadata with swatches | Manual visual review pending |
| E2 | Royal Silver is the default | Implemented | `DEFAULT_THEME_NAME = "royal-silver"`; restore-default action resets name and mode | — |
| E3 | Settings appearance previews | Implemented | `frontend/src/app/w/[workspaceId]/settings/page.tsx`: four preview cards with swatches, Light/Dark/Follow System cards, active-mode text, Restore default | Build verified; not visually inspected in browser |
| E4 | Persistence and legacy preference migration | Implemented | `synaptix_theme_name_v1`, `synaptix_theme_mode_v1`; legacy `synaptix_theme_pref_v3` migrated; system-mode `matchMedia` listener | — |
| E5 | Theme applied consistently and charts follow theme | Implemented | `<html data-theme="..." class="light|dark">`; `EChartView.tsx` `CHART_PALETTES[themeName][resolvedTheme]`; `WorkspaceShell` and landing page use `setThemeMode` | Manual review across all pages pending |
| E6 | Light, Dark and Follow System modes | Implemented | `ThemeMode = "light" | "dark" | "system"`; resolved mode drives ECharts and classes | — |
| E7 | Automated checks | Implemented | Frontend `eslint`, `tsc --noEmit`, `next build` passed | No automated visual regression tests |

## 6. Milestone F — Enterprise and Production

| ID | Requirement | Status | Implementation / Evidence | Remaining |
|---|---|---|---|---|
| F1 | Tenant isolation, security headers, token revocation, rate limiting | Implemented (local) | Security headers middleware, JWT `jti` revocation, rate limit, RLS in migrations `0001–0005` | Live PostgreSQL RLS runtime verification, external security audit |
| F2 | Admin audit log viewer and configurable retention/deletion | Partial | Audit events recorded for document access/sharing and `policy.*`; privacy/retention documentation exists | Admin audit browser UI, configurable retention/deletion jobs and API |
| F3 | Usage/cost reporting and enterprise analytics | Partial | Billing usage meters and policy summary counters | Cost/usage reporting dashboard and export |
| F4 | SSO/MFA via Auth0 OIDC | Partial | Auth0 OIDC configuration path and local fallback implemented in code | Tenant provisioning and live login verification |
| F5 | Production infrastructure (PostgreSQL, Redis, workers, private S3/R2) | Partial | Docker Compose and env examples exist; storage backend supports S3 | Not provisioned; Celery workers/Redis queued flows not exercised in production mode |
| F6 | Cloud deployment (Render + Vercel) | Partial | `render.yaml`, `frontend/vercel.json`, deployment docs | Not deployed or load-tested; 50 MB proxy timeout confirmation pending |
| F7 | Backups, monitoring, alerting and incident runbooks | Not started | Health endpoints `/health/live` exist | Backup/restore policy, monitoring and runbooks |
| F8 | Live payments | Not started | Prototype billing adapter only by design | Payment provider integration after owner approval |

## 7. Verification Evidence (2026-12-20)

| Check | Result |
|---|---|
| `backend`: `ruff check app tests` | Passed |
| `backend`: `mypy app` | Passed, 60 source files |
| `backend`: `pytest -q` | 27 passed |
| `backend`: `tests/eval/run_rag_eval.py` | 8/8 passed (local extractive fallback; live provider attempts returned `UnsupportedParamsError` in this environment) |
| `backend`: `alembic upgrade head --sql` (PostgreSQL URL) | Passed through `0005_multi_role_collaboration`; includes policy tables and RLS policies |
| `frontend`: `npm run lint` | Passed |
| `frontend`: `npm run typecheck` | Passed |
| `frontend`: `npm run build` | Passed, 16 routes including `/w/[workspaceId]/policies` |
| Node render smoke test of `MarkdownAnswer` | Passed (10 blocks rendered, 27 ms) |

## 8. Outstanding Before Final Release

1. Complete manual browser verification of Assistant answer rendering/streaming/copy/export/mobile tables, themes/settings previews and Policy Centre workflows.
2. Run `alembic upgrade head` and RLS isolation tests on a live PostgreSQL 16 + pgvector database.
3. Implement Milestone C research writing/editor/preferences/references, Milestone D diagram/report builder and Milestone F admin audit/retention/reporting.
4. Provision external providers (Auth0, LLM/embedding/reranker, S3/R2, Redis) and verify deployment on Render/Vercel only after explicit owner approval.
