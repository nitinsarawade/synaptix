# Synaptix Threat Model

> **Scope Note:** This document describes implemented technical controls and architectural boundaries verified in code and automated tests. It does **not** claim third-party certifications (SOC 2, ISO 27001, GDPR, or DPDP).

## 1. Key Assets & Trust Boundaries

1. **Workspace Tenant Isolation**: Authenticated callers only access resources where a `WorkspaceMembership` exists with sufficient role (`viewer`, `editor`, `owner`). PostgreSQL migrations `0001` & `0002` define `ENABLE/FORCE ROW LEVEL SECURITY` scoped by `NULLIF(current_setting('app.current_workspace_id', true), '')::uuid`.
2. **Untrusted Uploaded Files (`<= 50 MiB = 52,428,800 bytes`)**:
   - Streamed in 1 MiB chunks directly to disk without unbounded RAM buffering.
   - Validated on extension allowlist (`.pdf`, `.docx`, `.txt`, `.md`, `.csv`, `.xlsx`), declared MIME compatibility, non-zero size, PyMuPDF structure/encryption (`needs_pass`), PDF `/S /JavaScript` & `/S /Launch` XRef object actions, Office `vbaProject.bin` macros, and filename path-traversal sanitization (`sanitize_filename`).
   - Temporary files are always removed in `finally:` blocks, and storage failures roll back DB rows cleanly (`revoke_and_purge_document` / `storage.delete_key`).
3. **Authentication & Token Revocation**:
   - OIDC JWT validation when Auth0 is provisioned (`OD-02`); HS256 JWT / workspace mode in local environments.
   - `POST /api/v1/auth/logout` records the JWT `jti` inside `revoked_tokens`, immediately rejecting subsequent requests using that token (`401`).
   - Sliding-window rate limiting (`rate_limiter`) protects auth endpoints against brute-force attempts.
4. **Signed File Downloads & Security Headers**:
   - Downloads are minted as short-lived HMAC tokens (`POST .../signed-url`, `ttl=300s` default) scoped strictly to `(user_id, workspace_id, document_id)` and delivered with `Cache-Control: no-store, max-age=0`.
   - `SecurityHeadersMiddleware` applies `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, and `Permissions-Policy`.
5. **Prompt Injection & Analytics Safety**:
   - Document text is quarantined inside `<untrusted_document_context>` XML delimiters and never executed as instructions, SQL, or Python.
   - `AnalyticsQuerySpec` strictly quotes identifiers from an allowlist derived from `Dataset.schema_json` and uses DuckDB parameterized bindings.
6. **Secret & Log Hygiene**: Startup configuration fails fast if `APP_ENV=production` still uses placeholder local secrets; logs record IDs, statuses, and counts — never file bodies, prompts with raw tokens, or API keys.
