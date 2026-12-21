# Synaptix backend

FastAPI service and Celery integration for the Synaptix document intelligence workspace. The backend uses Python 3.12, async SQLAlchemy, Alembic migrations, local SQLite or PostgreSQL 16, local storage or S3-compatible storage, and optional Redis/Celery services.

## Local run

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The backend reads configuration from the repository-root `.env`. See `../.env.example` and `../docs/setup/local-development.md`.

## Database migrations

The Alembic migrations are in `alembic/versions/` and currently run from `0001` through `0005`:

```powershell
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head
```

SQLite local mode creates or updates its local schema during application startup. Use Alembic for PostgreSQL deployments.

## Checks

```powershell
.\.venv\Scripts\python.exe -m ruff check app tests
.\.venv\Scripts\python.exe -m mypy app
.\.venv\Scripts\python.exe -m pytest -q --disable-warnings
.\.venv\Scripts\python.exe tests/eval/run_rag_eval.py
```

## Layout

| Path | Responsibility |
| --- | --- |
| `app/main.py` | FastAPI application factory, middleware and lifespan |
| `app/core/` | Configuration, logging and security middleware |
| `app/api/` | HTTP routers |
| `app/models/` | SQLAlchemy models |
| `app/schemas/` | Pydantic request and response contracts |
| `app/services/` | Access control, documents, policies, storage and permissions |
| `app/rag/` | Retrieval, reranking, generation and citations |
| `app/parsers/` | Document parsing adapters |
| `app/analytics/` | Analytics and Data Studio services |
| `app/workers/` | Celery application and background task modules |
| `alembic/versions/` | PostgreSQL migration history |
| `tests/` | Unit, integration, security and evaluation tests |
