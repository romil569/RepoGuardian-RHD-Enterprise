# One compare.py start per model, so that all models can be unloaded before each run. TEMP stays inside claude-gate6.
Set-Location 'C:\Users\YOU\Desktop\RepoGuardian-RHD-Enterprise-main\claude-gate6'
$env:TEMP = $env:TMP = "$PWD\tmp"; $env:PYTHONIOENCODING = 'utf-8'
function P { $b = Get-CimInstance Win32_Battery; "$(Get-Date -Format s) battery status $($b.BatteryStatus) (1=on battery, 2=charger) charge $($b.EstimatedChargeRemaining)% | gpu $(nvidia-smi --query-gpu=memory.used,utilization.gpu,clocks.gr,power.draw --format=csv,noheader) | $((ollama ps | Select-Object -Skip 1) -join ' ; ')" }
foreach ($m in 'qwen3.5:4b','qwen3.5:9b=careful') {
  $n = $m -replace '[:=]','-'
  ollama ps | Select-Object -Skip 1 | ForEach-Object { ollama stop ($_ -split '\s+')[0] }
  Start-Sleep 5
  "start $m : $(P)" | Out-File "run6\power-$n.log" -Encoding utf8
  $j = Start-Process speed2\app\backend\.venv\Scripts\python.exe -ArgumentList 'final\bench\compare.py','final\app','speed\ten6',$m -NoNewWindow -PassThru -RedirectStandardOutput "run6\ten6-$n.log" -RedirectStandardError "run6\ten6-$n.err.log"
  $null = $j.Handle
  while (!$j.HasExited) { Start-Sleep 20; P | Out-File "run6\power-$n.log" -Append -Encoding utf8 }
  "end $m exit $($j.ExitCode)" | Out-File "run6\power-$n.log" -Append -Encoding utf8
}
'all done' | Out-File run6\done.txt
