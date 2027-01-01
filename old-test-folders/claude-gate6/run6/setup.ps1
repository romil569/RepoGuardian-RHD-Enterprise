# The README's start command, from the new folder, timed.
Set-Location 'C:\Users\YOU\Desktop\RepoGuardian-RHD-Enterprise-main\claude-gate6\final\app'
$b = Get-CimInstance Win32_Battery
"start $(Get-Date -Format s) battery status $($b.BatteryStatus) charge $($b.EstimatedChargeRemaining)%"
$t = [Diagnostics.Stopwatch]::StartNew()
.\scripts\start-dev.ps1 -Setup
"start-dev finished, success $?, after $([int]$t.Elapsed.TotalSeconds) s"
