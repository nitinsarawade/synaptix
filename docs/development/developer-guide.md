# Synaptix Developer Guide

## 1. Repository Conventions

- **Design Tokens (`frontend/src/app/globals.css`, `tailwind.config.ts`)**: Four themes — Royal Silver (default), Midnight Azure, Forest Sage, Warm Sandstone — selected via `data-theme` on `<html>` with `light`/`dark` classes (`frontend/src/lib/theme.tsx`). Keep semantic CSS variables central and never hardcode arbitrary hex colors inside page components. Add new chart series through `CHART_PALETTES` in `frontend/src/components/EChartView.tsx`. See `docs/design/themes.md`.
- **Upload Constant**: `52,428,800` bytes (`50 MiB`) must stay aligned across `frontend/src/lib/constants.ts`, `backend/app/services/storage_service.py`, and `backend/app/core/config.py`.
- **Migrations (`backend/alembic/versions/`)**: PostgreSQL 16 + pgvector schema lives in `0001_initial_schema.py`, `0002_billing_and_security.py`, `0003_document_access_control.py`, `0004_policy_management.py` and `0005_multi_role_collaboration.py`. Keep SQLite test helpers synchronized cleanly in `backend/app/db/session.py` (`ensure_local_sqlite_schema`).
- **Policies & Business Mode**: Policy lifecycle/permissions live in `backend/app/services/policy_service.py`; Business-mode scope filtering is in `backend/app/api/v1/chat.py`; UI is `frontend/src/app/w/[workspaceId]/policies/page.tsx`. See `docs/product/policies.md`.

## 2. Test & Quality Commands

```powershell
# Backend
cd backend
.\.venv\Scripts\python.exe -m ruff check app tests
.\.venv\Scripts\python.exe -m mypy app
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe tests/eval/run_rag_eval.py

# Frontend
cd frontend
npm run lint
npm run typecheck
# Clear stale .next cache if Windows OneDrive causes readlink issues:
Remove-Item -Recurse -Force .next -ErrorAction SilentlyContinue
npm run build
```

## 3. Key Feature Entry Points

- **Upload validation & streaming**: `backend/app/services/storage_service.py`, `backend/app/services/document_service.py`, `frontend/src/components/UploadDropzone.tsx`
- **AI Assistant streaming & citations**: `backend/app/api/v1/chat.py`, `backend/app/rag/{retriever,reranker,generator,citations}.py`, `frontend/src/app/w/[workspaceId]/assistant/page.tsx`
- **Interactive Data Studio**: `backend/app/analytics/analytics_service.py`, `frontend/src/components/EChartView.tsx`, `frontend/src/app/w/[workspaceId]/data-studio/page.tsx`
- **Policy Centre & Business mode**: `backend/app/models/policy.py`, `backend/app/services/policy_service.py`, `backend/app/api/v1/policies.py`, `frontend/src/app/w/[workspaceId]/policies/page.tsx`, assistant answer-mode selector in `frontend/src/app/w/[workspaceId]/assistant/page.tsx`
- **Themes & Appearance**: `frontend/src/lib/theme.tsx`, `frontend/src/app/globals.css`, `frontend/src/components/EChartView.tsx`, `frontend/src/app/w/[workspaceId]/settings/page.tsx`
- **Subscriptions & Entitlements**: `backend/app/billing/{plans,adapter,entitlements}.py`, `backend/app/api/v1/billing.py`, `frontend/src/app/w/[workspaceId]/pricing/page.tsx`
