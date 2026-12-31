# Stops the API, the web app and the PostgreSQL container. The database keeps its data.
$ErrorActionPreference = "Continue"
. (Join-Path $PSScriptRoot "common.ps1")
Stop-RepoGuardian
if (Get-Command docker -ErrorAction SilentlyContinue) {
  if (!$env:POSTGRES_PASSWORD) { $env:POSTGRES_PASSWORD = "unused-when-stopping" }
  & docker compose -f (Join-Path $Root "docker-compose.production.yml") stop
}
