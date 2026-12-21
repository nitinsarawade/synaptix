from __future__ import annotations

import re
from pathlib import Path
from textwrap import wrap
from zipfile import ZIP_DEFLATED, ZipFile

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
DELIVERY = ROOT.parent / "Synaptix_Delivery"
DOCS = DELIVERY / "Documentation"
DOCX_PATH = DOCS / "Synaptix_Prerequisites_and_Installation_Guide.docx"
PDF_PATH = DOCS / "Synaptix_Prerequisites_and_Installation_Guide.pdf"
ZIP_PATH = DELIVERY / "Synaptix_Project_Source_Clean.zip"
REPORT_PATH = DOCS / "Synaptix_Code_Cleanup_Report.md"

GUIDE = r"""# Synaptix Prerequisites and Installation Guide

Version: 1.0
Date: 21 December 2026

## A. Project overview

Synaptix is a document intelligence workspace for education, business and research use. It lets users upload documents, search readable content, ask evidence-grounded questions, view citations, compare documents, analyse datasets, manage policies and collaborate in workspaces.

The application has two main parts:

- The frontend is a Next.js web application in `frontend/`. It runs in the browser and provides the pages and user interface.
- The backend is a FastAPI service in `backend/`. It handles authentication, access control, documents, database access, search, AI calls, policies and collaboration.

The normal local connection is:

`Browser on port 3000` -> `Next.js frontend` -> `FastAPI API on port 8000` -> `SQLite database and local file storage`

The project also has an optional Docker setup for PostgreSQL 16 with pgvector, Redis 7 and MinIO.

This handover keeps the existing exhibition application. It does not add product features or change its intended scope.

## B. System requirements

### Minimum for the local SQLite setup

- Windows 10 or Windows 11. PowerShell 5.1 or newer is supported.
- 8 GB RAM.
- 10 GB free storage for the source, Python packages, Node packages and local data. More is needed for uploaded documents.
- Internet access for the first dependency installation. The application can run locally after packages are installed.
- A writable project folder.

### Recommended

- Windows 11 64-bit.
- 16 GB RAM.
- 20 GB or more free storage.
- A stable internet connection for dependency downloads and optional AI providers.
- Docker Desktop when you need PostgreSQL, Redis and MinIO.

The repository directly declares Python 3.12 and Node.js 22.12.0 or newer. It does not declare a specific CPU, GPU, screen size or browser version. Do not treat AI provider access as part of the local minimum setup.

## C. Software prerequisites

### Visual Studio Code

- Version: current stable release.
- Why: editor and terminal interface.
- Download: https://code.visualstudio.com/
- Install: download the Windows installer and accept the normal user installation options.
- Verify: open VS Code and use **Help > About**.

Recommended extensions are listed in `.vscode/extensions.json`. They improve editing only. They are not required for the application to run.

### Python

- Version: 3.12.x. The backend declares `>=3.12,<3.13`.
- Why: runs the FastAPI backend, database code, parsers, tests and workers.
- Download: https://www.python.org/downloads/
- Install: select **Add python.exe to PATH** in the Windows installer.
- Verify in a VS Code terminal:

```powershell
python --version
```

The output must start with `Python 3.12`.

### Node.js

- Version: 22.12.0 or newer. Node.js 22 LTS is recommended.
- Why: runs Next.js and the frontend build tools.
- Download: https://nodejs.org/
- Install: use the LTS Windows installer.
- Verify:

```powershell
node --version
npm --version
```

### Git

- Version: current Git for Windows.
- Why: source control and normal project maintenance.
- Download: https://git-scm.com/download/win
- Install: use the normal installer defaults unless your organisation has a policy.
- Verify:

```powershell
git --version
```

### Docker Desktop

- Version: current release with Docker Compose v2.
- Status: optional for the recommended SQLite setup. Required only for the PostgreSQL, Redis and MinIO Docker services.
- Download: https://www.docker.com/products/docker-desktop/
- Install: follow the Docker Desktop Windows installer. Start Docker Desktop before using Docker commands.
- Verify:

```powershell
docker --version
docker compose version
```

PostgreSQL, Redis and MinIO do not need separate Windows installations when Docker Desktop is used.

## D. Python environment setup

1. Open the project root in VS Code.
2. Open **Terminal > New Terminal**.
3. From the project root, create the virtual environment:

```powershell
python -m venv backend\.venv
```

4. Install the locked backend packages:

```powershell
backend\.venv\Scripts\python.exe -m pip install --upgrade pip
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.lock
```

5. Verify the backend environment:

```powershell
backend\.venv\Scripts\python.exe --version
backend\.venv\Scripts\python.exe -c "import fastapi, sqlalchemy; print('backend packages loaded')"
```

You can activate the environment, but activation is not required:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation, run the commands with the direct `backend\.venv\Scripts\python.exe` path or use:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

## E. Frontend environment setup

From the project root:

```powershell
cd frontend
npm ci
npm run typecheck
```

`npm ci` uses the committed `package-lock.json`. Use `npm install` only when you intentionally change frontend dependencies.

The frontend package declares Next.js 15, React 19, TypeScript, Tailwind CSS, Lucide icons and Apache ECharts.

## F. Database setup

### Recommended: SQLite local mode

SQLite is the recommended setup for a beginner and for the existing exhibition application. It needs no database server and no Docker.

The default configuration is:

```dotenv
DATABASE_URL=sqlite+aiosqlite:///./synaptix_local.sqlite3
```

When the API starts from `backend/`, the database file is normally `backend/synaptix_local.sqlite3`. The backend creates or updates the local schema during startup.

Local uploaded files and exports are stored in:

`backend/.synaptix_local_storage/`

Do not delete these paths if you need to keep local data.

### Optional: PostgreSQL 16 with pgvector

Use this mode when you need the Docker infrastructure closer to the production target.

1. Start Docker Desktop.
2. From the project root, run:

```powershell
docker compose up -d postgres redis minio
docker compose ps
```

3. In the root `.env`, use:

```dotenv
DATABASE_URL=postgresql+asyncpg://synaptix:change-me-local-only@localhost:5432/synaptix
```

4. Apply migrations from `backend/`:

```powershell
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head
```

The migration chain currently contains `0001` through `0005`.

5. Check the database service:

```powershell
docker compose logs postgres
```

The PostgreSQL service uses port `5432`. Redis uses `6379`. MinIO uses `9000` for its API and `9001` for its console.

## G. External services and API keys

The basic local SQLite setup can start without external provider credentials.

### OpenAI

- Variable: `OPENAI_API_KEY`.
- Status: optional for local startup. Needed for configured OpenAI AI operations.
- Obtain credentials: https://platform.openai.com/api-keys
- Configure only in the private root `.env`.
- Without it: OpenAI-backed generation or embedding is unavailable. Local fallback behavior may still support some workflows.

### Gemini

- Variable: `GEMINI_API_KEY`.
- Status: optional for local startup. Needed when Gemini is the selected live model provider.
- Obtain credentials: https://ai.google.dev/
- Configure only in `.env`.
- Without it: Gemini-backed generation is unavailable.

### Cohere

- Variable: `COHERE_API_KEY`.
- Status: optional for local startup. Needed for the configured Cohere reranker.
- Obtain credentials: https://dashboard.cohere.com/api-keys
- Configure only in `.env`.
- Without it: Cohere reranking is unavailable and the application can use its configured fallback path where supported.

### Auth0

- Variables: `AUTH0_DOMAIN`, `AUTH0_CLIENT_ID`, `AUTH0_CLIENT_SECRET`, `AUTH0_AUDIENCE`, `AUTH0_ISSUER`.
- Status: optional for local exhibition mode. Needed for an Auth0 OIDC deployment.
- Obtain credentials: https://auth0.com/
- Configure only in `.env`.
- Without it: local workspace authentication mode is used when the application is configured for local mode.

### S3-compatible storage

- Variables: `S3_ENDPOINT_URL`, `S3_REGION`, `S3_USE_SSL`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, `S3_BUCKET_NAME`.
- Status: optional in local mode. Required for a non-local deployment when local storage fallback is disabled.
- MinIO is provided locally by Docker. Cloud S3-compatible services need their own account and credentials.
- Without it: local mode uses the filesystem fallback. Production mode must not use ephemeral local storage.

### Billing providers

The exhibition application uses a prototype billing adapter. It does not claim to collect real payments. Do not add payment keys unless a separate approved integration is required.

## H. Environment variable configuration

1. From the project root, create the private environment file:

```powershell
Copy-Item .env.example .env
```

2. Open `.env` in VS Code.
3. For the beginner local setup, keep these values:

```dotenv
APP_ENV=local
DATABASE_URL=sqlite+aiosqlite:///./synaptix_local.sqlite3
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000
ENABLE_LOCAL_STORAGE_FALLBACK=true
LOCAL_STORAGE_DIR=.synaptix_local_storage
```

4. Replace only values that you need to change.
5. Leave optional API keys empty until you have valid credentials.

Never share `.env`. Never put a real key in `.env.example`, source code, a screenshot or a ZIP file.

## I. Run Synaptix in VS Code

### First run

1. Open VS Code.
2. Select **File > Open Folder**.
3. Open the extracted `Synaptix` source folder.
4. Open **Terminal > New Terminal**.
5. Confirm the terminal is at the project root:

```powershell
Get-Location
```

6. Create the environment file:

```powershell
Copy-Item .env.example .env
```

7. Create and install the backend environment:

```powershell
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.lock
```

8. Install the frontend packages:

```powershell
cd frontend
npm ci
cd ..
```

9. Keep SQLite mode. Do not start Docker for the first run.
10. Open terminal 1 and start the backend:

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

11. Open terminal 2 and start the frontend:

```powershell
cd frontend
npm run dev
```

12. Open `http://127.0.0.1:3000` in a browser.
13. Check the backend at `http://127.0.0.1:8000/health/live`.
14. Open the API documentation at `http://127.0.0.1:8000/docs`.

### Optional one-command preparation

From the project root:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1
```

To also start Docker services:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1 -StartContainers
```

## J. Local application URLs

- Frontend: `http://127.0.0.1:3000`
- Backend API: `http://127.0.0.1:8000`
- OpenAPI documentation: `http://127.0.0.1:8000/docs`
- Liveness: `http://127.0.0.1:8000/health/live`
- Readiness: `http://127.0.0.1:8000/health/ready`
- Education: `http://127.0.0.1:3000/education`
- Business: `http://127.0.0.1:3000/business`
- Research: `http://127.0.0.1:3000/research`

## K. Troubleshooting

### Python is not recognised

Install Python 3.12 from python.org. Select **Add python.exe to PATH**. Restart VS Code. Run `python --version` again.

### Node or npm is not recognised

Install Node.js 22 LTS from nodejs.org. Restart VS Code. Run `node --version` and `npm --version` again.

### Dependency installation errors

Check the versions first. Then run the install command from the correct folder. For frontend packages, use `npm ci` in `frontend/`. For backend packages, use the virtual environment Python path from the project root.

### Port already in use

Stop the old frontend or backend terminal. If you use another port, update `NEXT_PUBLIC_API_BASE_URL` for the frontend and use the same port in the backend command.

### Database connection failure

For SQLite, check `DATABASE_URL` and confirm the backend can write to `backend/`. For PostgreSQL, start Docker and run `docker compose ps` and `docker compose logs postgres`.

### Missing environment variables

Copy `.env.example` to `.env` in the source root. Restart the backend after changing `.env`.

### Invalid API keys

Check the key with the provider. Do not paste it into source code. Remove the invalid value or leave it empty to use local fallback behavior where supported.

### Backend startup error

Confirm that the command starts from `backend/`, that `backend/.venv` exists, and that `.env` is in the repository root. Read the first error in the backend terminal.

### Frontend startup error

Run `npm ci` in `frontend/`. If a OneDrive `EINVAL` readlink error occurs, clear only the generated `.next` folder and use `npm run build` followed by `npm run start`.

```powershell
cd frontend
Remove-Item -Recurse -Force .next -ErrorAction SilentlyContinue
npm run build
npm run start
```

### Migration error

Run migrations from `backend/`. Confirm the database URL is reachable. Do not delete the database or use `docker compose down -v` to hide a migration error.

### Windows PowerShell execution policy error

Use:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1
```

### File permission or path error

Use a writable local project folder. A synchronised folder can cause Next.js readlink errors. If needed, copy the source folder to a normal local folder such as `C:\Dev\Synaptix` and open that copy in VS Code.

## L. Stop and restart

To stop the backend or frontend, focus its terminal and press `Ctrl+C`.

To stop optional Docker services without deleting data:

```powershell
docker compose stop
```

To remove Docker containers but keep volumes:

```powershell
docker compose down
```

To start again:

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In another terminal:

```powershell
cd frontend
npm run dev
```

Do not run `docker compose down -v` unless you intend to delete local Docker volumes.

## M. Important project notes

- Keep `backend/synaptix_local.sqlite3` to preserve local database data.
- Keep `backend/.synaptix_local_storage/` to preserve local uploads and exports.
- Keep all files in `backend/alembic/versions/`. They are the migration history.
- Keep `.env` private. It is ignored by Git.
- The clean source ZIP excludes installed dependencies, generated output, secrets and local persistent data. Run the setup commands after extracting it.
- Update dependencies only when there is a documented reason. Review the lock files and run the checks before keeping an update.
- Run backend checks with Ruff, mypy and pytest. Run frontend checks with ESLint, TypeScript and the production build.
- Live AI providers, Auth0, S3 and live PostgreSQL RLS require their services and credentials. They were not claimed as verified by this guide.

## Verification commands

Backend:

```powershell
cd backend
.\.venv\Scripts\python.exe -m ruff check app tests
.\.venv\Scripts\python.exe -m mypy app
.\.venv\Scripts\python.exe -m pytest -q --disable-warnings
.\.venv\Scripts\python.exe tests/eval/run_rag_eval.py
```

Frontend:

```powershell
cd frontend
npm run lint
npm run typecheck
npm run build
```
"""


def markdown_lines() -> list[str]:
    return GUIDE.splitlines()


def pdf_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_pdf() -> int:
    lines: list[str] = []
    for raw in markdown_lines():
        text = raw.strip()
        if not text:
            lines.append("")
            continue
        if text.startswith("#"):
            text = text.lstrip("#").strip().upper()
            width = 76
        elif text.startswith("```"):
            text = text.replace("`", "") or " "
            width = 88
        else:
            text = re.sub(r"`([^`]*)`", r"\1", text)
            text = text.replace("->", "to")
            width = 88
        lines.extend(wrap(text, width=width, break_long_words=False, break_on_hyphens=False) or [""])

    pages: list[list[str]] = []
    page: list[str] = []
    for line in lines:
        if len(page) >= 54:
            pages.append(page)
            page = []
        page.append(line)
    if page:
        pages.append(page)

    objects: list[bytes] = [b"<< /Type /Catalog /Pages 2 0 R >>", b""]
    font_id = 3
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    page_ids: list[int] = []
    for page_lines in pages:
        content = ["BT", "/F1 9 Tf", "11 TL", "54 760 Td"]
        for line in page_lines:
            content.append(f"({pdf_escape(line)}) Tj")
            content.append("T*" if line else "0 -5 Td")
        content.append("ET")
        stream = "\n".join(content).encode("latin-1", errors="replace")
        content_id = len(objects) + 1
        objects.append(b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream")
        page_id = len(objects) + 1
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 {font_id} 0 R >> >> /Contents {content_id} 0 R >>".encode()
        )
        page_ids.append(page_id)
    objects[1] = f"<< /Type /Pages /Kids [{''.join(f'{p} 0 R ' for p in page_ids)}] /Count {len(page_ids)} >>".encode()

    output = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for index, obj in enumerate(objects, 1):
        offsets.append(len(output))
        output.extend(f"{index} 0 obj\n".encode())
        output.extend(obj)
        output.extend(b"\nendobj\n")
    xref = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode())
    output.extend(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    PDF_PATH.write_bytes(output)
    return len(pages)


def make_docx() -> int:
    document = Document()
    section = document.sections[0]
    section.top_margin = Inches(0.65)
    section.bottom_margin = Inches(0.65)
    section.left_margin = Inches(0.75)
    section.right_margin = Inches(0.75)
    styles = document.styles
    styles["Normal"].font.name = "Aptos"
    styles["Normal"].font.size = Pt(10)
    styles["Normal"].paragraph_format.space_after = Pt(5)
    for raw in markdown_lines():
        text = raw.strip()
        if not text:
            continue
        if text.startswith("#"):
            level = min(len(text) - len(text.lstrip("#")), 3)
            paragraph = document.add_heading(text.lstrip("#").strip(), level=level)
        elif text.startswith("- "):
            paragraph = document.add_paragraph(style="List Bullet")
            paragraph.add_run(text[2:])
        elif re.match(r"^\d+\. ", text):
            paragraph = document.add_paragraph(style="List Number")
            paragraph.add_run(re.sub(r"^\d+\. ", "", text))
        elif text.startswith("```"):
            continue
        else:
            paragraph = document.add_paragraph()
            paragraph.add_run(text)
        if text.startswith("# "):
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    document.core_properties.title = "Synaptix Prerequisites and Installation Guide"
    document.core_properties.subject = "Windows VS Code setup for Synaptix"
    document.save(DOCX_PATH)
    return len(document.paragraphs)


def should_skip(path: Path) -> bool:
    rel = path.relative_to(ROOT)
    parts = rel.parts
    excluded_dirs = {".git", ".next", "node_modules", ".venv", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".freebuff", ".cloud-attachments"}
    if any(part in excluded_dirs for part in parts):
        return True
    if path.name in {".env", "synaptix_local.sqlite3"}:
        return True
    if path.suffix.lower() in {".pyc", ".log", ".zip", ".pdf", ".docx"}:
        return True
    return False


def make_zip() -> int:
    count = 0
    with ZipFile(ZIP_PATH, "w", ZIP_DEFLATED) as archive:
        for path in sorted(ROOT.rglob("*")):
            if path.is_file() and not should_skip(path):
                archive.write(path, path.relative_to(ROOT).as_posix())
                count += 1
    return count


if __name__ == "__main__":
    DOCS.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text((ROOT / "docs/development/code-cleanup-report.md").read_text(encoding="utf-8"), encoding="utf-8")
    pdf_pages = make_pdf()
    docx_paragraphs = make_docx()
    zip_files = make_zip()
    print(f"PDF: {PDF_PATH} ({pdf_pages} pages)")
    print(f"DOCX: {DOCX_PATH} ({docx_paragraphs} paragraphs)")
    print(f"ZIP: {ZIP_PATH} ({zip_files} files)")
