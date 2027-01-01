param([string]$Out,[string]$Resume="",[string]$MessageFile="")
$t="C:\Users\YOU\Desktop\RepoGuardian-RHD-Enterprise-main\claude-hdr-test"
$env:PATH="$t\venv\Scripts;$env:PATH"
$S="$t\selftest".Replace('\','/'); $B="$S/box"
$c="C:\Users\YOU\AppData\Local\Claude-Data\...\claude.exe"
Set-Location "$t\selftest\box\clone"
$tools=@("Read","Grep","Glob","Edit","Write","Bash(python *hdr.py*)","PowerShell(python *hdr.py*)","Bash(git log *)","Bash(git show *)","Bash(git diff *)","Bash(git status *)")
$opts=@("--plugin-dir","$S/hdr-skill","--add-dir","$B/run","--allowedTools")+$tools+@("--output-format","json")
$OutputEncoding=New-Object System.Text.UTF8Encoding($false); [Console]::InputEncoding=$OutputEncoding
[Console]::OutputEncoding=$OutputEncoding
$sw=[Diagnostics.Stopwatch]::StartNew()
if($Resume){ $r=[IO.File]::ReadAllText($MessageFile) | & $c -p --resume $Resume @opts }
else { $r=$null | & $c -p "/hdr:fix $B/run/handoff.json" @opts }
$code=$LASTEXITCODE
[IO.File]::WriteAllText($Out,($r -join "`n"),$OutputEncoding)
"exit $code wall $([math]::Round($sw.Elapsed.TotalSeconds,1))s"
