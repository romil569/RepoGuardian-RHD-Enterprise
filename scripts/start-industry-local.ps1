# Starts PostgreSQL in Docker, updates its tables, then starts the API and the web app on Windows.
param([switch]$Setup, [switch]$NoBrowser)
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "common.ps1")
Import-EnvFile (Join-Path (Split-Path -Parent $Root) "RepoGuardian.env")

if (!(Get-Command docker -ErrorAction SilentlyContinue)) {
  throw "This mode needs Docker Desktop. Without it, use .\scripts\start-dev.ps1, which stores data in SQLite."
}
if (!$env:POSTGRES_PASSWORD) { throw "Set POSTGRES_PASSWORD first, for example in RepoGuardian.env next to this folder." }
if (!(Test-Path $VenvPython)) { throw "The backend is not installed yet. Run: .\scripts\start-dev.ps1 -Setup" }

& docker compose -f (Join-Path $Root "docker-compose.production.yml") up -d --wait postgres
if ($LASTEXITCODE -ne 0) { throw "PostgreSQL did not start." }
$env:DATABASE_URL = "postgresql+psycopg://repoguardian:$([uri]::EscapeDataString($env:POSTGRES_PASSWORD))@127.0.0.1:5432/repoguardian"
$env:DATA_BACKEND = "postgresql"
$env:QUEUE_BACKEND = "postgres"
$env:DEPLOYMENT_MODE = "INDUSTRY_LOCAL"
Push-Location $Backend
try { & $VenvPython -m alembic upgrade head } finally { Pop-Location }
if ($LASTEXITCODE -ne 0) { throw "Updating the database tables failed." }

$ready = Start-RepoGuardian -Setup:$Setup
Write-Host ""
& (Join-Path $PSScriptRoot "doctor.ps1") -Short
if ($ready -and !$NoBrowser) { Start-Process $WebUrl }
if (!$ready) { exit 1 }
