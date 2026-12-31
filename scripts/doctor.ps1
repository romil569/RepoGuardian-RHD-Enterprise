# Shows what is installed, what is running and which features are on. Never prints a secret.
param([switch]$Short)
$ErrorActionPreference = "Continue"
. (Join-Path $PSScriptRoot "common.ps1")
$script:Problems = 0

function Show($Name, $State, $Detail = "") {
  $color = switch ($State) { "OK" { "Green" } "PROBLEM" { "Red" } default { "Gray" } }
  if ($State -eq "PROBLEM") { $script:Problems++ }
  Write-Host ("{0,-22}" -f $Name) -NoNewline
  Write-Host ("{0,-9}" -f $State) -ForegroundColor $color -NoNewline
  Write-Host $Detail
}

function Show-Command($Name, $Command, [string[]]$Arguments, [bool]$Needed) {
  if (!(Get-Command $Command -ErrorAction SilentlyContinue)) {
    if ($Needed) { Show $Name "PROBLEM" "not installed, or not on PATH" } else { Show $Name "OFF" "not installed (optional)" }
    return
  }
  $version = try { (& $Command @Arguments 2>&1 | Select-Object -First 1 | Out-String).Trim() } catch { "installed" }
  Show $Name "OK" $version
}

function On-Off($Value) { if ($Value) { "on" } else { "off" } }

if (!$Short) {
  Write-Host "Programs"
  Show-Command "Python" "python" @("--version") $true
  Show-Command "Node.js" "node" @("--version") $true
  Show-Command "npm" "npm.cmd" @("--version") $true
  Show-Command "Git" "git" @("--version") $false
  Show-Command "GitHub CLI" "gh" @("--version") $false
  Show-Command "Ollama" "ollama" @("--version") $false
  Show-Command "Docker" "docker" @("--version") $false
  Write-Host ""
  Write-Host "Installation"
  if (Test-Path $VenvPython) { Show "Backend packages" "OK" "backend\.venv" } else { Show "Backend packages" "PROBLEM" "run .\scripts\start-dev.ps1 -Setup" }
  if (Test-Path (Join-Path $Frontend "node_modules")) { Show "Frontend packages" "OK" "frontend\node_modules" } else { Show "Frontend packages" "PROBLEM" "run .\scripts\start-dev.ps1 -Setup" }
  Write-Host ""
  Write-Host "Keys (only whether they are set)"
  foreach ($name in "GITHUB_TOKEN", "GITHUB_WEBHOOK_SECRET", "API_ACCESS_TOKEN", "GROQ_API_KEY", "OPENROUTER_API_KEY", "OPENAI_API_KEY") {
    if (Get-Setting $name) { Show $name "OK" "set" } else { Show $name "OFF" "not set (optional)" }
  }
  Write-Host ""
}

Write-Host "RepoGuardian"
$status = $null
try {
  $status = Get-Api "/api/system/status"
  Show "Backend" "OK" $ApiUrl
} catch {
  if (Test-Url "$ApiUrl/health") { Show "Backend" "PROBLEM" "it answers, but refused the status request. Check API_ACCESS_TOKEN." }
  else { Show "Backend" "PROBLEM" "no answer at $ApiUrl. Run .\scripts\start-dev.ps1, or see logs\backend.err.log" }
}
if (Test-Url $WebUrl) { Show "Web app" "OK" $WebUrl } else { Show "Web app" "PROBLEM" "no answer at $WebUrl. See logs\frontend.err.log" }

if ($status) {
  if ($status.database -eq "ok") { Show "Database" "OK" $status.database_kind } else { Show "Database" "PROBLEM" "the API cannot reach it" }
  switch ($status.live_ai_provider) {
    "not_configured" { Show "AI provider" "OFF" "none. Answers are built by rules from repository data." }
    "failing" { Show "AI provider" "PROBLEM" "configured ($($status.ai_providers_configured -join ', ')) but failing. Answers are built by rules." }
    default { Show "AI provider" "OK" "$($status.ai_provider), $($status.ai_model)" }
  }
  try {
    $github = Get-Api "/api/system/github" 15
    $signedIn = if ($github.signed_in) { "signed in" } else { "not signed in, public repositories only" }
    if ($github.reachable) { Show "GitHub" "OK" "$signedIn, $($github.rate_limit.remaining) of $($github.rate_limit.limit) requests left" }
    else { Show "GitHub" "PROBLEM" "$signedIn. $($github.detail)" }
  } catch { Show "GitHub" "PROBLEM" "the check failed: $($_.Exception.Message)" }
  Write-Host ""
  Write-Host "Features"
  Show "GitHub changes" "INFO" $(if ($status.github_writes -eq "disabled") { "off (read-only)" } else { "on for $($status.write_repository), each one after your approval" })
  Show "Background refresh" "INFO" $status.background_jobs
  Show "Webhooks" "INFO" $status.webhooks
  Show "Access token" "INFO" (On-Off $status.access_token_required)
  Show "Search" "INFO" $status.search
}

if ($script:Problems) { Write-Host ""; Write-Host "$($script:Problems) problem(s) found." }
if (!$Short -and $script:Problems) { exit 1 }
