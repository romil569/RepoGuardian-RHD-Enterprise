# Full tests, strictly one after the other, nothing else running. TEMP stays inside claude-gate6.
$root = 'C:\Users\YOU\Desktop\RepoGuardian-RHD-Enterprise-main\claude-gate6'
$env:TEMP = $env:TMP = "$root\tmp"; $env:PYTHONIOENCODING = 'utf-8'
$py = "$root\final\app\backend\.venv\Scripts\python.exe"
function Run($Name, $Folder, $List) {
  $t = [Diagnostics.Stopwatch]::StartNew()
  $j = Start-Process $py -ArgumentList $List -WorkingDirectory $Folder -NoNewWindow -PassThru -RedirectStandardOutput "$root\run6\test-$Name.log" -RedirectStandardError "$root\run6\test-$Name.err.log"
  $null = $j.Handle; $j.WaitForExit()
  "$Name exit $($j.ExitCode) after $([math]::Round($t.Elapsed.TotalSeconds,1)) s" | Out-File "$root\run6\tests-summary.txt" -Append -Encoding ascii
}
Run 'backend' "$root\final\app\backend" @('-m','pytest','-q')
Run 'hdr-skill' "$root\final\app" @('-m','pytest','-q','-c','NUL','--rootdir','hdr-skill','hdr-skill')
foreach ($n in 1..10) { Run "shown-$n" "$root\final\app\backend" @('-m','pytest','-q','tests\test_hdr_session.py::test_only_the_change_that_was_shown_can_be_committed') }
'all done' | Out-File "$root\run6\tests-summary.txt" -Append -Encoding ascii
