@echo off
cd /d "C:\Users\YOU\Desktop\RepoGuardian-RHD-Enterprise-main\claude-gate6\speed4\app\backend" && .venv\Scripts\python.exe -m pytest -q > "C:\Users\YOU\Desktop\RepoGuardian-RHD-Enterprise-main\claude-gate6\speed4-logs\tests-backend.log" 2>&1
cd /d "C:\Users\YOU\Desktop\RepoGuardian-RHD-Enterprise-main\claude-gate6\speed4\app" && backend\.venv\Scripts\python.exe -m pytest -q -c NUL --rootdir hdr-skill hdr-skill > "C:\Users\YOU\Desktop\RepoGuardian-RHD-Enterprise-main\claude-gate6\speed4-logs\tests-skill.log" 2>&1
echo done > "C:\Users\YOU\Desktop\RepoGuardian-RHD-Enterprise-main\claude-gate6\speed4-logs\tests-done.txt"
