# Local Development Setup

## 1. Prerequisites

- **Python 3.12** (backend `.venv` configured inside `backend/.venv`)
- **Node.js 22 LTS + npm** (`frontend/`)
- Optional for full containerized parity: **Docker Desktop** (`docker-compose.yml` provides PostgreSQL 16 + pgvector, Redis 7, MinIO).

## 2. Running Locally (Zero External Cloud Keys Required)

In `APP_ENV=local`, Synaptix starts immediately using SQLite (`.synaptix_local.sqlite3`), local disk object storage (`.synaptix_local_storage/`), HS256 local authentication + Demo Workspace access, and deterministic offline passage extraction:

### Terminal 1 — Backend API (`http://127.0.0.1:8000`)

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Terminal 2 — Frontend (`http://127.0.0.1:3000`)

```powershell
cd frontend
npm run dev
# Or production preview:
npm run build
npm run start
```

## 3. Running with Docker Infrastructure (Postgres + pgvector + Redis + MinIO)

```powershell
Copy-Item .env.example .env
docker compose up -d postgres redis minio
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## 4. Port & Body-Size Notes

- Max upload ceiling is **`52,428,800` bytes (50 MiB)** enforced uniformly in `frontend/src/lib/constants.ts` and `backend/app/core/config.py`.
- Next.js uploads go directly via `XMLHttpRequest` to FastAPI (`NEXT_PUBLIC_API_BASE_URL`) instead of buffering through a Next.js API route handler, avoiding Vercel 4.5 MB serverless body limits.
