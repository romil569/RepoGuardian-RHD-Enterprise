# RepoGuardian

![RepoGuardian scans a repository, then HDR connects, fixes one bug and shows that all tests pass](docs/media/preview.gif)

This is the real app on a Windows laptop. The bug was planted in a test copy. [Watch the full video](docs/media/preview.mp4) (75 seconds, no sound).

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

RepoGuardian helps you look after a GitHub repository. It reads the issues, pull requests, releases and source code, tells you what needs attention first, and answers questions with links to its sources. RHD, the Repository Health Director, is the part that does the analysis.

It only reads from GitHub, unless you turn writes on and approve a change yourself. It is free and runs on your own computer.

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
| Fix chosen findings in a copy on your computer, with a free local AI model | Fixes, Connect HDR |
| See what was done and decided | Audit log |

Reports list facts first. Statements that are only possible stand apart, with "Check this yourself" beside them.

## Start on Windows

You need [Python 3.12](https://www.python.org/downloads/) or newer and [Node.js 22](https://nodejs.org/) or newer. Download this project, open PowerShell in its folder and run:

```powershell
.\scripts\start-dev.ps1 -Setup
```

If Windows blocks scripts, use `.\scripts\start-dev.cmd -Setup`. The first run installs what the app needs, then <http://127.0.0.1:3000> opens. Enter a public repository, such as `romil569/RepoGuardian-Demo`. To stop, run `.\scripts\stop-dev.ps1`. Next time, `.\scripts\start-dev.ps1` is enough.

The [setup guide](docs/LOCAL_SETUP_GUIDE.md) covers requirements, GitHub sign-in, optional features and problems.

On Linux or macOS:

```bash
cd backend && python -m venv .venv && .venv/bin/pip install -r requirements.txt && cp .env.example .env
.venv/bin/python -m uvicorn app.main:app --port 8000
# in a second terminal
cd frontend && npm ci && npm run build && npm start
```

## Fix findings with HDR (optional)

HDR fixes findings that you choose. It uses [Ollama](https://ollama.com/download) and a free model on your computer.

1. Install and start Ollama. The Fixes page suggests a model for your computer and shows the command to download it.
2. Open **Fixes** and press **Connect HDR**. When the connection is real, the Command Deck opens.
3. Choose **Fast** (the default) or **Careful**, for hard bugs. Read the plan, tick what HDR may fix, and approve. HDR writes a test that fails, makes the smallest fix, runs all tests, and asks you before each local commit.

HDR never pushes. The default is **Report only**. It fixes code only in Python projects that have pytest tests. In other projects it writes plans and corrects documents. More in [hdr.md](docs/hdr.md).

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

## How accurate it is

| Measured | Result |
| --- | --- |
| Statements marked **Fact** | **92.2%** right (200 of 217). The target was 95% |
| Statements marked as only possible | **72.6%** right (135 of 186), so about 1 in 4 was wrong |
| HDR in **Fast** mode | fixed **13 of 20** small planted bugs |
| HDR in **Careful** mode | fixed **16 of 20** of the same bugs |

The first two come from 15 public repositories that the rules had not seen, read by one AI reader and not by a person. After that, the kinds of possible statements that were wrong most often were removed. The new share has not been measured, so expect 72.6%.

In the last run of the 20 bugs, no wrong fix passed. In the run before, one wrong fix passed all tests, so read every change before you approve it. [evaluation.md](docs/evaluation.md) and [hdr.md](docs/hdr.md) have the details.

## Current state

| | |
| --- | --- |
| Tests | 651 backend and HDR tests, 132 browser tests and the MCP checks pass. They run on GitHub for every pull request |
| Speed on one laptop (RTX 5050 8 GB) | First results of a normal repository in about 6 seconds, the full report in about 17, a refresh in about 4 |
| Tried for real | Windows 11, and read-only analyses of public repositories, compared with GitHub |
| Not tried yet | Private repositories on live GitHub, posting to GitHub, a real cloud model, Firefox and Safari |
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
