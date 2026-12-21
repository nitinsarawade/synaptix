#Requires -Version 5.1
<#
.SYNOPSIS
    Prepare the Synaptix development environment on Windows.

.DESCRIPTION
    Checks Python 3.12 and Node.js 22+, creates the backend virtual environment,
    installs locked backend dependencies, installs frontend dependencies and
    prepares the root .env file. SQLite and local file storage are the default.

.PARAMETER StartContainers
    Start the optional PostgreSQL, Redis and MinIO services with Docker Compose.

.EXAMPLE
    powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1

.EXAMPLE
    powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1 -StartContainers
#>
[CmdletBinding()]
param(
    [switch]$StartContainers
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot

function Write-Step {
    param([string]$Message)
    Write-Host ""
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Test-Command {
    param([string]$Name)
    return [bool](Get-Command $Name -ErrorAction SilentlyContinue)
}

Write-Step "Checking prerequisites"
if (-not (Test-Command 'python')) {
    throw "Python was not found on PATH. Install Python 3.12 and re-run this script."
}
$pythonVersion = (& python --version) -replace 'Python\s+', ''
if (-not $pythonVersion.StartsWith('3.12')) {
    throw "Python 3.12 is required (found $pythonVersion)."
}
Write-Host "  python $pythonVersion"

if (-not (Test-Command 'node')) {
    throw "Node.js was not found on PATH. Install Node.js 22.12.0 or newer."
}
$nodeVersion = (& node --version) -replace 'v', ''
if ([int]($nodeVersion.Split('.')[0]) -lt 22) {
    throw "Node.js 22 or newer is required (found $nodeVersion)."
}
Write-Host "  node $nodeVersion"

if (-not (Test-Command 'npm')) {
    throw "npm was not found on PATH. Install Node.js 22.12.0 or newer."
}
Write-Host "  npm $(& npm --version)"

$hasDocker = Test-Command 'docker'

Write-Step "Preparing .env"
$envPath = Join-Path $repoRoot '.env'
$envExample = Join-Path $repoRoot '.env.example'
if (Test-Path $envPath) {
    Write-Host "  .env already exists; leaving it untouched."
} else {
    Copy-Item $envExample $envPath
    Write-Host "  created .env from .env.example. Review it before use."
}

Write-Step "Creating Python virtual environment"
$venvPath = Join-Path $repoRoot 'backend\.venv'
$venvPython = Join-Path $venvPath 'Scripts\python.exe'
if (Test-Path $venvPython) {
    Write-Host "  reusing backend\.venv"
} else {
    & python -m venv $venvPath
    Write-Host "  created backend\.venv"
}

Write-Step "Installing backend dependencies"
& $venvPython -m pip install --upgrade pip --quiet
if ($LASTEXITCODE -ne 0) { throw "Failed to upgrade pip." }
& $venvPython -m pip install -r (Join-Path $repoRoot 'backend\requirements.lock') --quiet
if ($LASTEXITCODE -ne 0) { throw "Failed to install backend dependencies." }

Write-Step "Installing frontend dependencies"
Push-Location (Join-Path $repoRoot 'frontend')
try {
    & npm ci
    if ($LASTEXITCODE -ne 0) { throw "npm ci failed." }
} finally {
    Pop-Location
}

if ($StartContainers) {
    if (-not $hasDocker) {
        throw "Docker was not found. Install Docker Desktop or run without -StartContainers for SQLite mode."
    }
    Write-Step "Starting optional PostgreSQL, Redis and MinIO services"
    Push-Location $repoRoot
    try {
        & docker compose up -d postgres redis minio
        if ($LASTEXITCODE -ne 0) { throw "docker compose failed." }
        & docker compose ps
    } finally {
        Pop-Location
    }
} else {
    Write-Host "  skipped optional Docker services; SQLite local mode is ready."
}

Write-Step "Setup complete"
Write-Host @"
Next steps (two terminals):

  1) API:
       cd backend
       .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
     Verify: http://127.0.0.1:8000/health/live

  2) Web client:
       cd frontend
       npm run dev
     Open:  http://127.0.0.1:3000

Optional Docker services:
       powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1 -StartContainers

Documentation: docs/setup/local-development.md
"@
