$root = 'C:\Users\YOU\Desktop\RepoGuardian-RHD-Enterprise-main\claude-gate6'
Set-Location $root
$env:TEMP = $env:TMP = "$root\tmp"; $env:PYTHONIOENCODING = 'utf-8'; $env:PYTHONDONTWRITEBYTECODE = '1'
$py = "$root\final\app\backend\.venv\Scripts\python.exe"
function P { $b = Get-CimInstance Win32_Battery; "$(Get-Date -Format s) battery status $($b.BatteryStatus) (1=on battery, 2=charger) charge $($b.EstimatedChargeRemaining)% | gpu $(nvidia-smi --query-gpu=memory.used,utilization.gpu,clocks.gr,power.draw --format=csv,noheader) | $((ollama ps | Select-Object -Skip 1) -join ' ; ')" }
function Bench($Set, $Out, $Extra) {
  foreach ($m in 'qwen3.5:4b','qwen3.5:9b=careful') {
    $n = "$Set-" + ($m -replace '[:=]','-')
    ollama ps | Select-Object -Skip 1 | ForEach-Object { ollama stop ($_ -split '\s+')[0] }
    Start-Sleep 5
    "start $m : $(P)" | Out-File "run7\power-$n.log" -Encoding utf8
    $j = Start-Process $py -ArgumentList (@('last\bench\compare.py','last\app',$Out) + $Extra + @($m)) -NoNewWindow -PassThru -RedirectStandardOutput "run7\$n.log" -RedirectStandardError "run7\$n.err.log"
    $null = $j.Handle
    while (!$j.HasExited) { Start-Sleep 20; P | Out-File "run7\power-$n.log" -Append -Encoding utf8 }
    "end $m exit $($j.ExitCode)" | Out-File "run7\power-$n.log" -Append -Encoding utf8
  }
  'done' | Out-File "run7\$Set.done" -Encoding ascii
}
Bench 'fresh7' 'speed\fresh7' @('--fresh')
Bench 'ten7' 'speed\ten7' @()
ollama ps | Select-Object -Skip 1 | ForEach-Object { ollama stop ($_ -split '\s+')[0] }
$j = Start-Process $py -ArgumentList '-m','pytest','-q','tests\test_hdr_engine.py','tests\test_hdr_fast.py','tests\test_hdr_filter.py','tests\test_hdr_session.py','tests\test_hdr_handoff.py' -WorkingDirectory "$root\last\app\backend" -NoNewWindow -PassThru -RedirectStandardOutput "$root\run7\tests.log" -RedirectStandardError "$root\run7\tests.err.log"
$null = $j.Handle; $j.WaitForExit()
"exit $($j.ExitCode)" | Out-File run7\tests.done -Encoding ascii
