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

function Test-FromThisFolder($Id) {
  # True when the program, or the program that started it, has a command line pointing into this folder.
  $process = Get-CimInstance Win32_Process -Filter "ProcessId=$Id" -ErrorAction SilentlyContinue
  if (!$process) { return $false }
  $parent = Get-CimInstance Win32_Process -Filter "ProcessId=$($process.ParentProcessId)" -ErrorAction SilentlyContinue
  return ("$($process.CommandLine) $($process.ExecutablePath) $($parent.CommandLine) $($parent.ExecutablePath)") -match [regex]::Escape($Root)
}

function Write-PortInUse($Name, $Port) {
  if (@(Get-PortOwner $Port | Where-Object { Test-FromThisFolder $_ }).Count) { Write-Host "$Name is already running on port $Port." }
  else { Write-Warning "Port $Port is used by another program. It was left alone, so $Name could not start. Close that program and start again." }
}

function Test-WebBuild {
  # True when the finished web app is newer than its source and talks to the right API.
  $id = Join-Path $Frontend ".next\BUILD_ID"
  $address = Join-Path $Frontend ".next\api-url.txt"
  if (!(Test-Path $id) -or !(Test-Path $address) -or (Get-Content $address -Raw).Trim() -ne $env:NEXT_PUBLIC_API_URL) { return $false }
  $built = (Get-Item $id).LastWriteTimeUtc
  $sources = @("app", "components", "lib", "public" | ForEach-Object { Join-Path $Frontend $_ } | Where-Object { Test-Path $_ } | ForEach-Object { Get-ChildItem $_ -Recurse -File })
  $sources += @(Get-ChildItem $Frontend -File | Where-Object { $_.Name -ne "next-env.d.ts" -and $_.Name -notlike "*.tsbuildinfo" })
  return !($sources | Where-Object { $_.LastWriteTimeUtc -gt $built } | Select-Object -First 1)
}

function Build-Web {
  Write-Host "Preparing the web app. This is needed once after each change to it, and takes about a minute."
  $log = Join-Path $LogDir "frontend-build.log"
  $build = Start-Process -FilePath "npm.cmd" -ArgumentList "run", "build" -WorkingDirectory $Frontend -WindowStyle Hidden -PassThru -RedirectStandardOutput $log -RedirectStandardError "$log.err"
  $null = $build.Handle  # without this, Windows PowerShell 5.1 forgets the exit code
  $build.WaitForExit()
  if ($build.ExitCode -ne 0) { throw "Preparing the web app failed. See $log and $log.err." }
  Set-Content -Path (Join-Path $Frontend ".next\api-url.txt") -Value $env:NEXT_PUBLIC_API_URL -Encoding ASCII
}

function Start-RepoGuardian([switch]$Setup, [switch]$Dev) {
  New-Item -ItemType Directory -Force $LogDir | Out-Null
  # -Setup always completes the packages, so it also repairs an interrupted setup and updates an old one.
  $running = @(8000, 3000 | ForEach-Object { Get-PortOwner $_ } | Where-Object { Test-FromThisFolder $_ }).Count
  if ($Setup -and $running) { throw "RepoGuardian is running from this folder. Run .\scripts\stop-dev.ps1 first, then start the setup again." }
  if ($Setup) {
    Write-Host "Installing the backend packages. The first time, this can take a few minutes."
    if (!(Test-Path $VenvPython)) { & python -m venv (Join-Path $Backend ".venv") }
    & $VenvPython -m pip install --quiet --disable-pip-version-check -r (Join-Path $Backend "requirements.txt")
    if ($LASTEXITCODE -ne 0) { throw "Installing the backend packages failed. Check your internet connection, then run the setup again." }
    Write-Host "Installing the frontend packages. This can take a few minutes too."
    & npm.cmd ci --no-audit --no-fund --prefix $Frontend
    if ($LASTEXITCODE -ne 0) { throw "Installing the frontend packages failed. Check your internet connection, then run the setup again." }
  } elseif (!(Test-Path (Join-Path $Backend ".venv\Scripts\uvicorn.exe")) -or !(Test-Path (Join-Path $Frontend "node_modules"))) {
    throw "RepoGuardian is not installed completely. Run: .\scripts\start-dev.ps1 -Setup"
  }
  $envFile = Join-Path $Backend ".env"
  if ($Setup -and !(Test-Path $envFile)) {
    Copy-Item (Join-Path $Backend ".env.example") $envFile
    Write-Host "Created backend\.env with safe defaults. GitHub writes are off."
  }

  if (!$env:NEXT_PUBLIC_API_URL) { $env:NEXT_PUBLIC_API_URL = $ApiUrl }
  $webFree = !(Get-PortOwner 3000).Count
  if ($webFree -and !$Dev -and !(Test-WebBuild)) { Build-Web }

  if ((Get-PortOwner 8000).Count) {
    Write-PortInUse "The API" 8000
  } else {
    Start-Process -FilePath $VenvPython -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000" -WorkingDirectory $Backend -WindowStyle Hidden -RedirectStandardOutput (Join-Path $LogDir "backend.out.log") -RedirectStandardError (Join-Path $LogDir "backend.err.log")
  }
  if (!$webFree) {
    Write-PortInUse "The web app" 3000
  } else {
    # The finished app opens pages at once. -Dev is slower and only for changing the code of the web app.
    # The full path is in the command line, so that stop-dev can tell our web app from other programs.
    Start-Process -FilePath "node.exe" -ArgumentList "`"$(Join-Path $Frontend 'next.mjs')`"", $(if ($Dev) { "dev" } else { "start" }), "--hostname", "127.0.0.1" -WorkingDirectory $Frontend -WindowStyle Hidden -RedirectStandardOutput (Join-Path $LogDir "frontend.out.log") -RedirectStandardError (Join-Path $LogDir "frontend.err.log")
  }
  $api = Wait-Url "API" "$ApiUrl/health" 60
  $web = Wait-Url "Web app" $WebUrl 90
  return ($api -and $web)
}

function Stop-RepoGuardian {
  # Only programs on our two ports whose own or parent command line points into this folder.
  $stopped = 0
  foreach ($port in 8000, 3000) {
    foreach ($id in (Get-PortOwner $port)) {
      if (!(Get-Process -Id $id -ErrorAction SilentlyContinue)) { continue }
      if (!(Test-FromThisFolder $id)) {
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
