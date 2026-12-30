# RepoGuardian

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

RepoGuardian helps you look after a GitHub repository. It reads the issues, pull requests, releases and source code, tells you what needs attention first, and answers questions with links to its sources. RHD, the Repository Health Director, is the part that does the analysis.

It only reads from GitHub, unless you turn writes on and approve a change yourself.

## What it does

| You want to | Where |
| --- | --- |
| See what needs attention, and why | Overview |
| Understand a repository that you do not know | Ask RHD, Code |
| Check an issue for duplicates, missing details and related changes | Issues, Investigate |
| Judge the risk of a pull request | Pull requests |
| Check whether a release can go out | Releases |
| Find technical debt | Code, Maintenance |
| Catch up on the week | Weekly brief |
| Decide on suggested comments and labels | Approvals |
| Fix chosen findings in your own clone, with Claude Code | Fixes |
| See what was done and decided | Audit log |

Every answer keeps verified facts, interpretations, hypotheses and unknowns apart, and shows a confidence level with its reason.

## Start on Windows

```powershell
.\scripts\start-dev.ps1 -Setup
```

Then open <http://127.0.0.1:3000> and enter a repository. The [setup guide](docs/LOCAL_SETUP_GUIDE.md) covers requirements, GitHub sign-in, optional features and problems.

On Linux or macOS:

```bash
cd backend && python -m venv .venv && .venv/bin/pip install -r requirements.txt && cp .env.example .env
.venv/bin/python -m uvicorn app.main:app --port 8000
# in a second terminal
cd frontend && npm ci && npm run dev
```

## How it works

```mermaid
flowchart LR
  G[GitHub] -->|read| S[Staged analysis]
  W[Signed webhooks] --> S
  S --> D[(SQLite or PostgreSQL)]
  D --> T[Triage, risk, health and release rules]
  D --> R[Search: BM25 and TF-IDF]
  T --> A[Answers with sources]
  R --> A
  A -.->|optional rephrasing| M[Language model]
  T --> Q[Suggested change]
  Q --> H{Your approval}
  H -->|approved| G
```

The findings come from rules, not from a language model. If you connect one (Ollama, Groq, OpenRouter or OpenAI), it rephrases the result and helps to pick the analysis for an unclear question. Its text is dropped when it cites an unknown source or adds a number. More in [architecture.md](docs/architecture.md).

## Current state

| | |
| --- | --- |
| Tests | 433 backend and HDR tests, 104 browser tests and the MCP checks pass |
| Tried for real | Windows 11, and read-only analyses of four public repositories, compared with GitHub. About 3 of 4 statements were right on repositories it had never seen |
| Not tried yet | Private repositories on live GitHub, posting to GitHub, CI on GitHub, or a real cloud model |
| Public demo | <https://repoguardian-rhd.vercel.app> runs an earlier version |
| Not included | User accounts, GitHub App sign-in, meaning-based search, trained models |

[RELEASE_READINESS.md](docs/RELEASE_READINESS.md) has the details. [evaluation.md](docs/evaluation.md) has measured results and their limits.

## Documents

- [Setup guide](docs/LOCAL_SETUP_GUIDE.md) and [deployment](docs/deployment.md)
- [Security](docs/security.md) and [privacy](docs/privacy.md)
- [HDR, which fixes findings](docs/hdr.md)
- [API](docs/api.md) and [MCP server](docs/mcp.md)
- [Project audit](docs/COMPREHENSIVE_PROJECT_AUDIT.md) and [roadmap](docs/IMPLEMENTATION_ROADMAP.md)
- [Contributing](CONTRIBUTING.md)

Files in `docs/` marked "Historical record" describe earlier versions.
