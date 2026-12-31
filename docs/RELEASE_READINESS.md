# Release readiness

31 December 2026.

| Release | Verdict |
| --- | --- |
| Use on your own computer | **Ready**, for read-only use on your own computer. Treat ratings as a reason to look, not as a decision |
| Update the public demo | **Not yet.** Needs a green CI run, the database migration and a check after deploying |
| Production use by a team | **Not ready.** No user accounts, monitoring or tested backups |
| Agensi skill | **Ready for your manual upload.** Not submitted, not reviewed by Agensi |

## What was checked, and how

- **Automated**: a test in the repository covers it.
- **For real**: it was tried on Windows 11 or against the real outside service.
- **Deployed**: the improved version runs in public.

| Area | Automated | For real | Deployed | Still needed |
| --- | --- | --- | --- | --- |
| Backend and API | Yes | Yes, on Windows and Linux | No | |
| Web app | Yes, 132 browser tests in Chrome. One clicks every control in four layouts | Yes, in Chrome and Edge on Windows. On 31 December 74 features, 23 HDR steps and every control on 15 pages were used in Chrome. After the fixes that this led to, all 74 and all 23 passed | No | Firefox, Safari and a screen reader |
| Reading public repositories | Yes, against synthetic responses | Yes, four repositories compared with GitHub | No | |
| Reading a private repository | Yes, against synthetic responses | **Not tested** | No | One analysis with your sign-in |
| Posting approved comments and labels | Yes, against synthetic GitHub | **Not tested** | Off | Your decision to turn it on |
| Webhooks | Yes | **Not tested** | No | A secret and a public address |
| SQLite | Yes | Yes | - | |
| PostgreSQL 16 | Yes, 81 tests | Yes, with migrations, on Linux | No | Migration of the hosted database |
| Rephrasing answers with Ollama, Groq, OpenRouter or OpenAI | Yes, against a stand-in | **Not tested** | No | A key and one try each |
| HDR with a local model | Yes | Yes, on Windows 11 with Ollama: connect, plan, stop, commit, undo and put back. Fixes measured on 20 small bugs, see [hdr.md](hdr.md) | - | Your own look at every change |
| HDR in Claude Code | Yes, 37 tests | Up to the plan only | - | A real fix that you approve |
| MCP server | Yes | Yes, with the real API | - | One try inside your MCP client |
| Windows scripts | One check of the start address | Yes, with a new setup that followed only the README | - | |
| Containers | CI job written | Images built and the full set ran on Linux with one real analysis on 2026-12-30. Docker Desktop **not tested** | No | One run on Docker Desktop |
| CI | - | Yes, on GitHub for every push and pull request. The browser tests use the production build | - | |
| AWS Terraform | No | No | No | It is a skeleton without resources |

The public site at `repoguardian-rhd.vercel.app` still runs the old version. It was not checked or changed in this work.

## Test results

Run on 31 December 2026.

| Command | Result |
| --- | --- |
| `pytest -q` in `backend` | 614 passed on Linux with the final code. 612 passed on Windows 11 with commit `08d82fe`, before the last two tests were added |
| HDR plugin tests, Windows 11 | 36 passed, 1 skipped, which cannot run on Windows |
| Product flow, sync, attack, access and HDR handoff tests on PostgreSQL 16, with migrations up, down and up | 81 passed |
| `npm run lint`, `typecheck`, `build` (frontend) | Passed |
| `npm run e2e` on the production build | 132 passed, 4 skipped by design (Linux). Tests that failed on the way were fixed and run again |
| `npm run typecheck`, `npm test` (MCP) | Passed |

The containers were built on 30 December and not again after the speed changes.

The browser tests cover the ten steps: open, connect, analyze, watch progress, read findings, open evidence, ask follow-ups, see recommendations, approve and reject, and find both in the audit log.

## Before you update the public demo

1. Push to a branch and wait for all CI jobs.
2. Back up the database, then run `alembic upgrade head` against it.
3. Deploy the API first. The new web app sends a header that the old API refuses.
4. Deploy the web app and run one analysis in a private browser window.
5. Check that `/api/system/status` shows `PUBLIC_READ_ONLY` and `github_writes: disabled`.

## Risks to know about

- Ratings and duplicate suggestions come from fixed rules. Read them as a reason to look, not as a decision. On repositories the rules had never seen, 92.2% of the facts and 72.6% of the possible statements were right. See [evaluation.md](evaluation.md).
- About 1 in 7 new questions did not reach the matching analysis. The app says when it guessed.
- Everything that is open is read, up to 1,000 issues and 1,000 pull requests. Older closed work stops at 300 issues and 200 pull requests, and source at 600 files. The app says when a limit was reached.
- Changed files are read for up to 100 open pull requests when you are signed in to GitHub, and 25 otherwise. The others are rated by their title, and the app says so.
- One shared access token is the only sign-in.
- The web pages on port 3000 answer any host name. They hold no data. The API on port 8000, which has the data, refuses other names and other websites. Both answer only on this computer.
- The security checks look for wording and credential patterns. They are not a vulnerability scan, and nothing here is a security certification.

## The Agensi skill

It is a separate package in `agensi-skill/` and works without this application. Its [requirements document](AGENSI_REQUIREMENTS_MAPPING.md) reports 69 passing tests, a valid format, and live runs on 3 public repositories. An earlier build also passed on Windows 11, and Claude Code lists the installed skill. The requirements document says what was not tested.
