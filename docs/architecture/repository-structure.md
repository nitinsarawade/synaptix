# Repository Structure

The repository keeps application code separate from documentation and local data.

```text
Synaptix/
├── frontend/
│   ├── src/app/                 Next.js routes and pages
│   ├── src/components/          Shared React components
│   ├── src/lib/                API client, themes and helpers
│   ├── public/                  Public frontend assets, when present
│   └── package.json             Frontend commands and dependencies
├── backend/
│   ├── app/api/                 FastAPI route modules
│   ├── app/core/                Configuration, logging and security middleware
│   ├── app/db/                  Async database engine and session lifecycle
│   ├── app/models/              SQLAlchemy models
│   ├── app/schemas/             Pydantic API contracts
│   ├── app/services/            Business, access, storage and policy services
│   ├── app/rag/                 Retrieval, reranking and generation
│   ├── app/parsers/             Document parsing adapters
│   ├── app/analytics/           Dataset and chart services
│   ├── app/workers/             Celery application and worker tasks
│   ├── alembic/versions/        Database migrations 0001 through 0005
│   └── tests/                   Unit, integration, security and evaluation tests
├── database/init/               PostgreSQL extension setup
├── docs/                        Maintained project documentation
├── scripts/                     Setup, verification and packaging helpers
├── tests/                       Root-level test resources, if used
├── .vscode/                     Editor recommendations only
├── .env.example                 Safe configuration template
├── docker-compose.yml           Optional local infrastructure
└── README.md                    Short project introduction and quick start
```

## Runtime boundaries

1. The browser loads the Next.js frontend on port 3000.
2. The frontend calls the FastAPI backend on port 8000.
3. The backend reads SQLite in the recommended no-Docker mode.
4. PostgreSQL, Redis and MinIO are optional Docker services for a fuller local setup.
5. Document access checks run in the backend before document-derived data is returned.

## Generated and persistent files

The following are local runtime data and are not source code:

- `backend/.venv/` — Python virtual environment.
- `frontend/node_modules/` — installed JavaScript packages.
- `frontend/.next/` — Next.js build output.
- `backend/synaptix_local.sqlite3` — local database.
- `backend/.synaptix_local_storage/` — local uploaded documents and exports.
- `.env` — private local configuration.

These paths are ignored by Git and are excluded from source ZIP deliveries. Keep the database and storage folders when you need to preserve local data.
