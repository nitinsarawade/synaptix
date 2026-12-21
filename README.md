# Synaptix

Synaptix is a document intelligence workspace for education, business and research use. Users can upload documents, search readable content, ask evidence-grounded questions, view citations, compare documents, analyse datasets, manage policies, and collaborate in workspaces.

This repository contains the existing exhibition application. This handover does not add product features or change the intended exhibition scope.

## Technology stack

- Frontend: Next.js 15, React 19, TypeScript, Tailwind CSS and Apache ECharts.
- Backend: FastAPI, SQLAlchemy async, Alembic, Pydantic and Celery integration.
- Local database: SQLite with `aiosqlite`.
- Optional full local services: PostgreSQL 16 with pgvector, Redis 7 and MinIO through Docker Compose.
- Storage: local filesystem in local mode, or private S3-compatible storage when configured.
- AI: optional OpenAI, Gemini and Cohere provider keys. Local mode has deterministic offline fallbacks for supported workflows.

## Main features already implemented

- Education, business and research experiences.
- Workspace isolation and private-by-default document access control.
- Document upload, parsing, retrieval, citations and exports.
- Streaming assistant responses and business policy mode.
- Policy lifecycle, comparison and audit information.
- Data Studio, document comparison and reusable workflows.
- Multi-role workspace governance and collaboration tasks.
- Four themes with light, dark and system modes.
- Backend security, migrations and automated tests.

## Repository structure

```text
frontend/                 Next.js web client
  src/app/                App Router pages and workspace routes
  src/components/         Shared UI components
  src/lib/                API client, themes and frontend helpers
backend/                  FastAPI service and worker code
  app/api/                HTTP routes
  app/models/             SQLAlchemy models
  app/schemas/            API data contracts
  app/services/           Access, document, policy and storage logic
  app/rag/                Retrieval, reranking and generation pipeline
  alembic/versions/       Database migrations 0001 through 0005
  tests/                  Backend unit, integration and security tests
database/                 PostgreSQL extension initialisation scripts
docs/                     Architecture, setup, security and product documents
scripts/                  Windows/Linux setup and verification scripts
.vscode/                  Recommended VS Code extensions
.env.example              Safe environment template
docker-compose.yml        Optional PostgreSQL, Redis and MinIO services
```

## Quick local run on Windows

This path uses SQLite and local storage. Docker is not required.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1 -SkipContainers
```

Then use two VS Code terminals.

Backend:

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Frontend:

```powershell
cd frontend
npm run dev
```

Open `http://127.0.0.1:3000`. The API is at `http://127.0.0.1:8000` and the local API documentation is at `http://127.0.0.1:8000/docs`.

## Optional Docker services

Use Docker Desktop when you need PostgreSQL, Redis and MinIO:

```powershell
docker compose up -d postgres redis minio
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head
```

Review `.env` before using PostgreSQL. Do not run `docker compose down -v` unless you intend to delete local Docker volumes.

## Checks

```powershell
cd backend
.\.venv\Scripts\python.exe -m ruff check app tests
.\.venv\Scripts\python.exe -m mypy app
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe tests/eval/run_rag_eval.py
cd ..\frontend
npm run lint
npm run typecheck
npm run build
```

## Configuration and safety

Copy `.env.example` to `.env` and review it. The real `.env` is ignored by Git. Never share API keys, passwords, local database files or uploaded documents.

The full beginner guide is delivered outside this source folder as:

`Synaptix_Delivery/Documentation/Synaptix_Prerequisites_and_Installation_Guide.pdf`

`Synaptix_Delivery/Documentation/Synaptix_Prerequisites_and_Installation_Guide.docx`

Additional technical documents are in `docs/`.
