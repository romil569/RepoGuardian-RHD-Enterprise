# Release readiness

30 December 2026.

| Release | Verdict |
| --- | --- |
| Use on your own computer | **Ready to try.** Do one run on Windows first |
| Update the public demo | **Not yet.** Needs a green CI run, the database migration and a check after deploying |
| Production use by a team | **Not ready.** No user accounts, monitoring or tested backups |
| Agensi skill | **Ready for your manual upload.** Not submitted, not reviewed by Agensi |

## What each check means

- **Automated**: a test in the repository covers it.
- **Run locally**: it was run by hand in the development container (Linux).
- **Live**: it was tried against the real outside service.
- **Deployed**: the improved version runs in public.

| Area | Automated | Run locally | Live | Deployed | Still needed |
| --- | --- | --- | --- | --- | --- |
| Backend and API | Yes, 194 tests | Yes | - | No | |
| Web app | Yes, 29 browser tests in Chrome | Yes | - | No | Firefox, Safari and a screen reader |
| Reading from GitHub | Yes, against synthetic responses | Yes | **No** | No | One analysis on your computer |
| Posting approved comments and labels | Yes, against synthetic GitHub | Yes | **No** | Off | Your decision to turn it on |
| Webhooks | Yes | - | No | No | A secret and a public address |
| SQLite | Yes | Yes | - | - | |
| PostgreSQL 16 | Yes, 20 tests | Yes, with migrations | - | No | Migration of the hosted database |
| Ollama | Yes, against a stand-in | No | No, for this version | - | One try. The old version was tried on 20 August 2026 |
| Groq, OpenRouter, OpenAI | Yes, against a stand-in | No | **No** | No | A key and one try each |
| MCP server | Yes | Yes, with the real API | - | - | One try inside your MCP client |
| Windows scripts | No | PowerShell 7 on Linux | - | - | One run on Windows |
| Containers | CI job written | Compose file validated | - | No | First image build |
| CI | - | Its commands were run locally | **Not run on GitHub** | - | A push |
| AWS Terraform | No | No | No | No | It is a skeleton without resources |

The public site at `repoguardian-rhd.vercel.app` still runs the old version. It was not checked or changed in this work.

## Test results

The raw output is in [test-logs](test-logs).

| Command | Result |
| --- | --- |
| `pytest -q` | 194 passed |
| `pytest backend/tests/test_product_flow.py` on PostgreSQL 16 | 20 passed |
| `alembic` up, down, up | Passed on SQLite and PostgreSQL |
| `npm run lint`, `typecheck`, `build` (frontend) | Passed |
| `npm run e2e` | 29 passed, 4 skipped by design. In the last full run one test failed because its own fake data no longer matched an address. The test was corrected and passed when run again on its own |
| `npm run typecheck`, `npm test` (MCP) | Passed |
| `docker compose -f docker-compose.production.yml config` | Valid |

The browser tests cover the ten steps: open, connect, analyze, watch progress, read findings, open evidence, ask follow-ups, see recommendations, approve and reject, and find both in the audit log.

## Before you update the public demo

1. Push to a branch and wait for all CI jobs.
2. Back up the database, then run `alembic upgrade head` against it.
3. Deploy the API first. The new web app sends a header that the old API refuses.
4. Deploy the web app and run one analysis in a private browser window.
5. Check that `/api/system/status` shows `PUBLIC_READ_ONLY` and `github_writes: disabled`.

## Risks to know about

- Accuracy on real repositories is unknown. See [evaluation.md](evaluation.md). In particular, only 9 of 20 new questions reached the matching analysis. The rest got a plain search.
- Large repositories are read up to a limit (300 issues, 200 pull requests, 600 files by default). The app says when a limit was reached.
- One shared access token is the only sign-in.
- The security checks look for wording and credential patterns. They are not a vulnerability scan, and nothing here is a security certification.

## The Agensi skill

It is a separate package in `agensi-skill/` and works without this application. Its [requirements document](AGENSI_REQUIREMENTS_MAPPING.md) reports 40 passing tests, a valid format, and live runs on 3 public repositories. It was not tested on Windows or macOS, on a private repository, on a large real repository, or installed in Claude Code, Codex or Cursor.
