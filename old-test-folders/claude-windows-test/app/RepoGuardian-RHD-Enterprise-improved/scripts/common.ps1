# Shared by the other scripts. Works in Windows PowerShell 5.1 and PowerShell 7.
$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root "backend"
$Frontend = Join-Path $Root "frontend"
$LogDir = Join-Path $Root "logs"
$ApiUrl = "http://127.0.0.1:8000"
$WebUrl = "http://127.0.0.1:3000"
$VenvPython = Join-Path $Backend ".venv\Scripts\python.exe"

function Import-EnvFile($Path) {
  if (!(Test-Path $Path)) { return }
  foreach ($raw in Get-Content $Path) {
    $line = $raw.Trim()
    if (!$line -or $line.StartsWith("#") -or !$line.Contains("=")) { continue }
    $name, $value = $line.Split("=", 2)
    if ($name.Trim()) { [Environment]::SetEnvironmentVariable($name.Trim(), $value.Trim().Trim('"'), "Process") }
  }
  Write-Host "Loaded settings from $Path (values are not shown)"
}

function Get-Setting($Name) {
  $value = [Environment]::GetEnvironmentVariable($Name)
  if ($value) { return $value }
  foreach ($file in @((Join-Path (Split-Path -Parent $Root) "RepoGuardian.env"), (Join-Path $Backend ".env"))) {
    if (!(Test-Path $file)) { continue }
    $line = Get-Content $file | Where-Object { $_ -match "^\s*$Name\s*=" } | Select-Object -Last 1
    if ($line) { return $line.Split("=", 2)[1].Trim().Trim('"') }
  }
  return $null
}

function Get-Api($Path, $Seconds = 5) {
  $headers = @{}
  $token = Get-Setting "API_ACCESS_TOKEN"
  if ($token) { $headers["Authorization"] = "Bearer $token" }
  return Invoke-RestMethod -UseBasicParsing -TimeoutSec $Seconds -Headers $headers -Uri "$ApiUrl$Path"
}

function Test-Url($Url) {
  try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 -Uri $Url | Out-Null; return $true } catch { return $false }
}

function Wait-Url($Name, $Url, $Seconds) {
  $deadline = (Get-Date).AddSeconds($Seconds)
  while ((Get-Date) -lt $deadline) {
    if (Test-Url $Url) { Write-Host "$Name is ready: $Url"; return $true }
    Start-Sleep -Seconds 1
  }
  Write-Warning "$Name did not answer at $Url within $Seconds seconds. See the files in $LogDir."
  return $false
}

function Get-PortOwner($Port) {
  $rows = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
  if ($rows) { return @($rows | Select-Object -ExpandProperty OwningProcess -Unique) }
  return @()
}

function Start-RepoGuardian([switch]$Setup) {
  New-Item -ItemType Directory -Force $LogDir | Out-Null
  if (!(Test-Path $VenvPython)) {
    if (!$Setup) { throw "The backend is not installed yet. Run: .\scripts\start-dev.ps1 -Setup" }
    Write-Host "Creating the Python environment"
    & python -m venv (Join-Path $Backend ".venv")
    & $VenvPython -m pip install --quiet -r (Join-Path $Backend "requirements.txt")
    if ($LASTEXITCODE -ne 0) { throw "Installing the backend packages failed." }
  }
  if (!(Test-Path (Join-Path $Frontend "node_modules"))) {
    if (!$Setup) { throw "The frontend is not installed yet. Run: .\scripts\start-dev.ps1 -Setup" }
    Write-Host "Installing the frontend packages"
    & npm.cmd ci --prefix $Frontend
    if ($LASTEXITCODE -ne 0) { throw "Installing the frontend packages failed." }
  }
  $envFile = Join-Path $Backend ".env"
  if ($Setup -and !(Test-Path $envFile)) {
    Copy-Item (Join-Path $Backend ".env.example") $envFile
    Write-Host "Created backend\.env with safe defaults. GitHub writes are off."
  }

  if ((Get-PortOwner 8000).Count) {
    Write-Host "Port 8000 is already in use. Leaving that program alone."
  } else {
    Start-Process -FilePath $VenvPython -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000" -WorkingDirectory $Backend -WindowStyle Hidden -RedirectStandardOutput (Join-Path $LogDir "backend.out.log") -RedirectStandardError (Join-Path $LogDir "backend.err.log")
  }
  if ((Get-PortOwner 3000).Count) {
    Write-Host "Port 3000 is already in use. Leaving that program alone."
  } else {
    if (!$env:NEXT_PUBLIC_API_URL) { $env:NEXT_PUBLIC_API_URL = $ApiUrl }
    Start-Process -FilePath "npm.cmd" -ArgumentList "run", "dev" -WorkingDirectory $Frontend -WindowStyle Hidden -RedirectStandardOutput (Join-Path $LogDir "frontend.out.log") -RedirectStandardError (Join-Path $LogDir "frontend.err.log")
  }
  $api = Wait-Url "API" "$ApiUrl/health" 60
  $web = Wait-Url "Web app" $WebUrl 90
  return ($api -and $web)
}

function Stop-RepoGuardian {
  # Only programs on our two ports whose own or parent command line points into this folder.
  $folder = [regex]::Escape($Root)
  $stopped = 0
  foreach ($port in 8000, 3000) {
    foreach ($id in (Get-PortOwner $port)) {
      $process = Get-CimInstance Win32_Process -Filter "ProcessId=$id" -ErrorAction SilentlyContinue
      if (!$process) { continue }
      $parent = Get-CimInstance Win32_Process -Filter "ProcessId=$($process.ParentProcessId)" -ErrorAction SilentlyContinue
      if (("$($process.CommandLine) $($process.ExecutablePath) $($parent.CommandLine) $($parent.ExecutablePath)") -notmatch $folder) {
        Write-Host "Leaving process $id on port $port alone. It was not started from this folder."
        continue
      }
      Write-Host "Stopping process $id on port $port"
      Stop-Process -Id $id -Force -ErrorAction SilentlyContinue
      $stopped++
    }
  }
  if (!$stopped) { Write-Host "RepoGuardian is not running." }
}
