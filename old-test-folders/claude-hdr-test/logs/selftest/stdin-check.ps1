$e=New-Object System.Text.UTF8Encoding($false); $OutputEncoding=$e; [Console]::InputEncoding=$e; [Console]::OutputEncoding=$e
[IO.File]::ReadAllText($args[0]) | python -c "import sys; print(sys.stdin.buffer.read())"
$null | python -c "import sys; print(sys.stdin.buffer.read())"
