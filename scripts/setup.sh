#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Synaptix — prepare the development environment (macOS / Linux / Git Bash)
# ---------------------------------------------------------------------------
# Usage:
#   ./scripts/setup.sh                         # SQLite local mode
#   START_CONTAINERS=1 ./scripts/setup.sh      # also start Docker services
# ---------------------------------------------------------------------------
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"
step() { printf '\n==> %s\n' "$1"; }

step "Checking prerequisites"
command -v python >/dev/null 2>&1 || { echo "Python not found. Install Python 3.12."; exit 1; }
PY_VERSION="$(python -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
[ "$PY_VERSION" = "3.12" ] || { echo "Python 3.12 required (found $PY_VERSION)."; exit 1; }
echo "  python $PY_VERSION"

command -v node >/dev/null 2>&1 || { echo "Node.js not found. Install Node.js 22.12.0 or newer."; exit 1; }
NODE_MAJOR="$(node -p 'process.versions.node.split(".")[0]')"
[ "$NODE_MAJOR" -ge 22 ] || { echo "Node.js 22+ required (found $(node --version))."; exit 1; }
echo "  node $(node --version)"

step "Preparing .env"
if [ -f .env ]; then
  echo "  .env already exists; leaving it untouched."
else
  cp .env.example .env
  echo "  created .env from .env.example; review it before use."
fi

step "Creating Python virtual environment"
if [ -x backend/.venv/bin/python ]; then
  echo "  reusing backend/.venv"
else
  python -m venv backend/.venv
  echo "  created backend/.venv"
fi

PYTHON_BIN="backend/.venv/bin/python"
if [ ! -x "$PYTHON_BIN" ] && [ -x backend/.venv/Scripts/python.exe ]; then
  PYTHON_BIN="backend/.venv/Scripts/python.exe"
fi

step "Installing backend dependencies"
"$PYTHON_BIN" -m pip install --upgrade pip --quiet
"$PYTHON_BIN" -m pip install -r backend/requirements.lock --quiet

step "Installing frontend dependencies"
(cd frontend && npm ci)

if [ "${START_CONTAINERS:-0}" = "1" ]; then
  command -v docker >/dev/null 2>&1 || { echo "Docker is required when START_CONTAINERS=1."; exit 1; }
  step "Starting optional PostgreSQL, Redis and MinIO services"
  docker compose up -d postgres redis minio
  docker compose ps
else
  echo "  skipped optional Docker services; SQLite local mode is ready."
fi

step "Setup complete"
cat <<'EOF'
Next steps (two terminals):

  1) API:
       cd backend
       source .venv/bin/activate
       uvicorn app.main:app --host 127.0.0.1 --port 8000
     Verify: http://127.0.0.1:8000/health/live

  2) Web client:
       cd frontend
       npm run dev
     Open:  http://127.0.0.1:3000

Documentation: docs/setup/local-development.md
EOF
