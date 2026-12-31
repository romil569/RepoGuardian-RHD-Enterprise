# Starts the API and the web app. The first time, run it with -Setup to install both.
# -Dev shows changes to the web app's code at once, but opens pages much more slowly.
param([switch]$Setup, [switch]$Dev, [switch]$NoBrowser)
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "common.ps1")

Import-EnvFile (Join-Path (Split-Path -Parent $Root) "RepoGuardian.env")
$ready = Start-RepoGuardian -Setup:$Setup -Dev:$Dev
Write-Host ""
& (Join-Path $PSScriptRoot "doctor.ps1") -Short
if ($ready -and !$NoBrowser) { Start-Process $WebUrl }
if (!$ready) { exit 1 }
