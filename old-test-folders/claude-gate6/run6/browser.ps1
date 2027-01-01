# real.mjs in one browser, with power state every 20 s.
param($Channel, $Out, $Extra)
Set-Location 'C:\Users\YOU\Desktop\RepoGuardian-RHD-Enterprise-main\claude-gate6'
function P { $b = Get-CimInstance Win32_Battery; "$(Get-Date -Format s) battery status $($b.BatteryStatus) (1=on battery, 2=charger) charge $($b.EstimatedChargeRemaining)% | $((ollama ps | Select-Object -Skip 1) -join ' ; ')" }
$list = @('final\bench\real.mjs','final\app\frontend',$Out,$Channel); if ($Extra) { $list += $Extra }
P | Out-File "run6\power-$Channel.log" -Encoding utf8
$j = Start-Process node.exe -ArgumentList $list -NoNewWindow -PassThru -RedirectStandardOutput "run6\$Channel.log" -RedirectStandardError "run6\$Channel.err.log"
$null = $j.Handle
while (!$j.HasExited) { Start-Sleep 10; P | Out-File "run6\power-$Channel.log" -Append -Encoding utf8 }
"exit $($j.ExitCode)" | Out-File "run6\$Channel.done" -Encoding ascii
