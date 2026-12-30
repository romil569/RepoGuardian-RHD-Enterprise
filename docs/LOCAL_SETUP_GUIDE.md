# Local setup guide (Windows)

This takes about ten minutes. You need [Python 3.12](https://www.python.org/downloads/) or newer and [Node.js 22](https://nodejs.org/) or newer. The [GitHub CLI](https://cli.github.com/) is optional and gives you higher limits and your private repositories.

## 1. Start it

Open PowerShell in the project folder:

```powershell
.\scripts\start-dev.ps1 -Setup
```

If Windows blocks scripts, use `.\scripts\start-dev.cmd -Setup`. The first run installs the packages and creates `backend\.env` with safe defaults. The app then opens at <http://127.0.0.1:3000>. After that, `.\scripts\start-dev.ps1` is enough.

The script leaves programs alone that already use port 3000 or 8000. If an old copy of RepoGuardian is running, stop it first.

## 2. Sign in to GitHub (optional)

```powershell
gh auth login
```

Without this, GitHub allows about 60 requests an hour, and only public repositories work.

## 3. Analyze a repository

Enter `owner/name` or a GitHub link on the welcome page, for example `romil569/RepoGuardian-Demo`. The analysis only reads. Progress is shown, and it continues if you close the page.

Then try "What should I fix first?" or open an issue and choose Investigate.

## 4. Check that all is well

```powershell
.\scripts\doctor.ps1
```

It shows the API, web app, database, AI provider, GitHub access and enabled features, and never prints a key. To stop, run `.\scripts\stop-dev.ps1`.

## Optional features

Edit `backend\.env`, then stop and start.

| Goal | Setting |
| --- | --- |
| Rephrase answers with a local model | Start Ollama. Set `OLLAMA_MODEL` to a model that you have |
| Rephrase answers with a cloud model | One of `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `OPENAI_API_KEY`. Private repositories stay local unless you set `ALLOW_EXTERNAL_MODEL_FOR_PRIVATE_REPOS=true` |
| No model at all | `AI_PROVIDER_MODE=deterministic` |
| Post approved comments and labels | `GITHUB_WRITE_MODE=enabled` and `ALLOWED_WRITE_REPOSITORY=owner/name`. Each change still needs your approval |
| Ask for a token before showing data | `API_ACCESS_TOKEN`, at least 16 random characters |
| Fix findings with HDR | See [Set up once](hdr.md#set-up-once). It is optional |
| Refresh on a schedule | `REPO_SYNC_INTERVAL_MINUTES=60` |

You can also keep these settings in `RepoGuardian.env` next to the project folder. They take priority.

## Keeping your existing data

An older SQLite database gets the new columns automatically at the first start. Make a copy of the `.db` file in `backend\` before that. Refresh each repository once so that code search and the new checks have data.

## PostgreSQL instead of SQLite

With Docker Desktop: set `POSTGRES_PASSWORD` in `RepoGuardian.env`, then run `.\scripts\start-industry-local.ps1`. To run everything in containers, copy `.env.example` to `.env`, set the password and run `docker compose -f docker-compose.production.yml up --build`. HDR is not available in containers.

## Run the tests

```powershell
backend\.venv\Scripts\python -m pytest -q

cd frontend
npm run lint
npm run typecheck
npm run build
npx playwright install chromium   # once
npm run e2e

cd ..\mcp-server
npm ci
npm run typecheck
npm test
```

The tests use synthetic data. They never contact GitHub or a model provider.

## If something goes wrong

| What you see | What to do |
| --- | --- |
| "The RepoGuardian API is not answering" | Run the doctor script. Read `logs\backend.err.log` |
| "GitHub rate limit" | Wait until the time shown, or run `gh auth login` |
| "GitHub denied access" | Your account or token cannot read that repository |
| "The API is already running on port 8000" | RepoGuardian is already started. Open the page, or run the stop script first |
| Another program uses port 3000 or 8000 | Close that program, then start again |
| Status 400 on every request | You opened the API under another host name. Add it to `TRUSTED_HOSTS` |

## What was tested

Setup, start, doctor and stop ran on Windows 11 with PowerShell 5.1, Python 3.12 and Node 24, on the computer this project belongs to. The backend tests, the build and the MCP tests passed there too. The second of five runs found that the page opened by the start script did not load. That is fixed, see the last run in [RELEASE_READINESS.md](RELEASE_READINESS.md).

Not tested: Windows 10, Windows on ARM, and Docker Desktop. The backend tests also passed on Linux with Python 3.13 and 3.14. Setup with those versions was not run on Windows.
