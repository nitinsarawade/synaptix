# Local Development Setup

This guide runs the existing Synaptix exhibition application on Windows, macOS, Linux or Git Bash.

## 1. Required tools

| Tool | Project requirement | Verify |
| --- | --- | --- |
| Python | 3.12.x | `python --version` |
| Node.js | 22.12.0 or newer | `node --version` |
| npm | Bundled with Node.js | `npm --version` |
| Git | Current Git for Windows or Git | `git --version` |

Docker Desktop is optional for the recommended SQLite setup. Install it only when you want the PostgreSQL, Redis and MinIO services in `docker-compose.yml`.

VS Code extensions are recommended in `.vscode/extensions.json`. They are not required at runtime.

## 2. First-time setup on Windows

Run this from the repository root:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1 -SkipContainers
```

The script checks Python and Node.js, creates `backend/.venv`, installs the locked backend packages, creates `.env` only when it does not exist, and installs frontend packages.

The script never overwrites `.env` and does not delete the database or storage folders.

Manual equivalent:

```powershell
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.lock
cd frontend
npm ci
cd ..
Copy-Item .env.example .env
```

If PowerShell blocks the setup script, use the command above with `-ExecutionPolicy Bypass`. If activation is blocked, you can use the direct `backend\.venv\Scripts\python.exe` path in every command.

## 3. Configuration

The only tracked configuration template is `.env.example`. Copy it to `.env` in the repository root.

The safe local defaults are:

```dotenv
APP_ENV=local
DATABASE_URL=sqlite+aiosqlite:///./synaptix_local.sqlite3
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000
ENABLE_LOCAL_STORAGE_FALLBACK=true
LOCAL_STORAGE_DIR=.synaptix_local_storage
```

The backend accepts the root `.env` when it starts from either the repository root or `backend/`.

Do not share `.env`. It can contain passwords or provider keys.

## 4. Recommended local mode: SQLite

SQLite is the recommended no-Docker setup for the exhibition application.

- Database file: `backend/synaptix_local.sqlite3` when the API starts from `backend/`.
- Uploaded files and exports: `backend/.synaptix_local_storage/` when local storage is used.
- Tables: created or updated by the local startup schema helper.
- External database service: not required.
- Redis and MinIO: not required for the basic local run.

Keep the database and storage folders if you want to preserve local users, workspaces and uploaded documents.

## 5. Optional Docker mode

Docker Desktop provides PostgreSQL 16 with pgvector, Redis 7 and MinIO:

```powershell
docker compose up -d postgres redis minio
docker compose ps
```

For PostgreSQL mode, change `DATABASE_URL` in the root `.env` to:

```dotenv
DATABASE_URL=postgresql+asyncpg://synaptix:change-me-local-only@localhost:5432/synaptix
```

Apply all migrations:

```powershell
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head
```

The current migration chain is `0001` through `0005`.

The Docker service ports are:

- PostgreSQL: `5432`
- Redis: `6379`
- MinIO API: `9000`
- MinIO console: `9001`

Stop services without deleting their volumes:

```powershell
docker compose stop
```

Remove the containers but keep the volumes:

```powershell
docker compose down
```

Do not use `docker compose down -v` unless you intend to delete the local Docker database, Redis data and MinIO data.

## 6. Start Synaptix

Open two VS Code terminals.

Terminal 1 — backend:

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Terminal 2 — frontend:

```powershell
cd frontend
npm run dev
```

Open `http://127.0.0.1:3000`.

The frontend calls `http://127.0.0.1:8000` through `NEXT_PUBLIC_API_BASE_URL`.

## 7. Local URLs

- Web application: `http://127.0.0.1:3000`
- API: `http://127.0.0.1:8000`
- API documentation in local mode: `http://127.0.0.1:8000/docs`
- Liveness: `http://127.0.0.1:8000/health/live`
- Readiness: `http://127.0.0.1:8000/health/ready`
- Education experience: `http://127.0.0.1:3000/education`
- Business experience: `http://127.0.0.1:3000/business`
- Research experience: `http://127.0.0.1:3000/research`

## 8. Verification commands

Backend:

```powershell
cd backend
.\.venv\Scripts\python.exe -m ruff check app tests
.\.venv\Scripts\python.exe -m mypy app
.\.venv\Scripts\python.exe -m pytest -q --disable-warnings
.\.venv\Scripts\python.exe tests/eval/run_rag_eval.py
```

PostgreSQL migration SQL without connecting to a database:

```powershell
$env:DATABASE_URL="postgresql+asyncpg://synaptix:test@localhost:5432/synaptix"
.\.venv\Scripts\python.exe -m alembic upgrade head --sql
```

Frontend:

```powershell
cd ..\frontend
npm run lint
npm run typecheck
npm run build
```

## 9. Production preview and OneDrive workaround

If Next.js reports an `EINVAL` readlink error under a OneDrive folder:

```powershell
cd frontend
Remove-Item -Recurse -Force .next -ErrorAction SilentlyContinue
npm run build
npm run start
```

The development server is the normal local command. The production preview uses the built `.next` folder.

## 10. Troubleshooting

| Problem | Action |
| --- | --- |
| `python` is not recognised | Install Python 3.12 and enable **Add Python to PATH**. Restart VS Code. |
| `node` or `npm` is not recognised | Install Node.js 22.12.0 or newer. Restart VS Code. |
| Python package install fails | Confirm Python is 3.12, then run `backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.lock` again. |
| Frontend package install fails | Run `npm cache verify`, delete only `frontend/node_modules`, then run `npm ci`. |
| Port 8000 is busy | Stop the old API process, or use another API port and update `NEXT_PUBLIC_API_BASE_URL`. |
| Port 3000 is busy | Stop the old frontend process, or run `npm run dev -- --port 3001`. |
| API calls fail | Confirm the backend is running and the frontend URL matches `NEXT_PUBLIC_API_BASE_URL`. |
| Database connection fails in SQLite mode | Check that `DATABASE_URL` starts with `sqlite+aiosqlite:///` and that the backend can write its folder. |
| PostgreSQL connection fails | Start Docker, run `docker compose ps`, and check `docker compose logs postgres`. |
| Migration fails | Check the database URL, confirm the database is reachable, and run the command from `backend/`. Do not delete data to bypass a migration error. |
| Missing API key | Provider keys are optional in local mode. Add them to `.env` only when you need the related live provider. |
| PowerShell execution policy blocks a command | Use `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1 -SkipContainers`. |
| File permission or path error | Move the project to a normal writable folder outside a synchronised folder, then open that new folder in VS Code. |

## 11. External providers

Local mode can start without external provider credentials. Live provider features require valid credentials:

- OpenAI: `OPENAI_API_KEY`.
- Gemini: `GEMINI_API_KEY`.
- Cohere: `COHERE_API_KEY`.
- Auth0: the `AUTH0_*` variables.
- S3-compatible storage: the `S3_*` variables when local storage fallback is disabled.

The project does not claim that a provider integration works until valid credentials and an integration test are available.
