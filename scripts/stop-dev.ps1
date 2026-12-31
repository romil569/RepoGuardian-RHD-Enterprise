# Stops the API and the web app that were started from this folder.
$ErrorActionPreference = "Continue"
. (Join-Path $PSScriptRoot "common.ps1")
Stop-RepoGuardian
