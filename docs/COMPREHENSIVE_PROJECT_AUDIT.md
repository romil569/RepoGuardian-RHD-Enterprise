# Comprehensive project audit

Audited on 30 December 2026: the uploaded copy `RepoGuardian-RHD-Enterprise-main`, before any change. Every finding was found by reading the named file, and most were confirmed by running it. Paths are those of the uploaded copy. Files marked "removed" no longer exist in the improved copy.

**Result: 13 Critical or High, 25 Medium and 12 Low findings. All Critical and High findings are fixed in the improved copy, except where the "Now" column says otherwise.** "Tested" means that an automated test covers it.

## How it was before

The project had a sound base: FastAPI with SQLAlchemy and Alembic, a Next.js app, an MCP server, 78 passing backend tests, repository-scoped queries, secret redaction and an approval step before any GitHub write. Lint, type checks, both builds and the MCP tests passed.

The main problem was the distance between what the screens and documents said and what the code did. Several buttons did nothing, some displayed agent steps never ran, and part of the search and queue code could not work.

## Critical and High

| Severity | Finding | Where | Why it matters | Solution | Now |
| --- | --- | --- | --- | --- | --- |
| Critical | A local app sent its data to the public server by default | `frontend/lib/api.ts` | Repository names and questions, including private ones, left the computer when one variable was missing | Default to `127.0.0.1:8000`. Only a Vercel build falls back to the public API | Fixed in `next.config.ts` |
| Critical | A server `GITHUB_TOKEN` could show private repositories to anonymous visitors in public mode | `backend/app/github/client.py`, `services/rhd.py` | Anyone could name a private repository that the token can read | Refuse private repositories in public mode | Fixed, tested |
| Critical | No authentication on any API route, and foreign host names accepted | `backend/app/main.py` | Anyone who can reach the port can read private data. A web page could reach a local install through DNS rebinding | Optional `API_ACCESS_TOKEN`, and a host allow-list that is on by default locally | Fixed, tested. There are still no user accounts |
| High | All visitors' conversations and repositories were listed to everyone in public mode | `api/routes/workspace_v5.py`, `repositories.py` | Leaks other people's questions | Scope them to a random browser id | Fixed, tested. This separates visitors, it is not a login |
| High | The caller could approve its own action with `approved: true` | `api/routes/platform.py` | Defeats the human approval rule | The server ignores the field | Fixed, tested |
| High | Unsigned webhooks accepted when no secret was set | `api/routes/github_webhook.py` | Anyone could trigger work | Refuse webhooks without a secret, unless a test setting allows them | Fixed, tested |
| High | GitHub writes were on by default in the code | `core/config.py` | The brief asks for read-only by default | Default `GITHUB_WRITE_MODE=disabled` | Fixed, tested |
| High | A forged `X-Forwarded-For` header avoided rate limits | `main.py` | Makes the limits useless | Trust it only behind a named proxy | Fixed, tested |
| High | Agent steps were recorded as COMPLETED without running | `platform/agent_supervisor.py` | Invented results | Each agent now runs a real function and stores its real output, or says that it was skipped | Fixed, tested |
| High | Analysis results were marked `evidence_validated` without a check, and later stages never retried | `services/serverless_jobs.py` | False assurance, and stuck analyses | Validate citations. Count attempts per stage. Compare times in UTC | Fixed, tested |
| High | Every refresh deleted the code index, and code was stored with placeholder vectors | `services/indexing.py` | Source code could not be found by search | Separate indexes, real terms, file and line references | Fixed, tested |
| High | The two search methods ran the same function, so the "hybrid" result was one method counted twice | `rag/agentic.py` | Search quality was overstated | BM25 and TF-IDF with rank fusion, and correct removal of duplicates | Fixed, measured in [evaluation.md](evaluation.md) |
| High | Queued work was never processed. The worker image only printed a message | `backend/Dockerfile.worker`, `platform/queue.py` | Webhooks had no effect | A runner inside the API, or `python -m app.worker` | Fixed, tested on SQLite and PostgreSQL. The container itself was not run |

## Medium

| Area | Finding | Where | Now |
| --- | --- | --- | --- |
| Agents | `rhd_investigate_issue` imported a function that did not exist | `platform/tool_registry.py` | Fixed, tested |
| Agents | Architecture diagrams contained invented connections but were labelled as evidence | `services/architecture_inference.py` | Drawn only from real imports |
| AI | Cloud providers returned `NOT_IMPLEMENTED` while the status said connected, and answers never used the gateway | `platform/model_gateway.py` | Adapters written and tested against a local stand-in. No real provider was called |
| GitHub | Only the first page of results was read | `github/client.py` | Pagination, with limits that are shown to the user |
| GitHub | One comment request per issue | `services/github_sync.py` | One repository-wide request |
| GitHub | Rate limits were reported as sign-in failures | `github/client.py` | Separate errors, with the time to retry |
| GitHub | `GITHUB_AUTH_MODE` was ignored, and unchecked input reached the `gh` command | `github/client.py`, `api/routes/repositories.py` | Respected, and names are validated |
| Scoring | An empty repository scored 100, HEALTHY | `services/advanced_intelligence.py` | "Not enough data" until three dimensions have data |
| Scoring | Repeated investigations of one issue counted several times | `services/advanced_intelligence.py` | Each open issue counts once |
| Scoring | An author's own comment counted as the first response | `services/advanced_intelligence.py` | Ignored |
| Scoring | Pull request risk used words in the title, and suggested the author as reviewer | `services/pr_intelligence.py` | Uses changed files and what imports them |
| Scoring | Duplicate scores had boosts for the demo issues | `agents/tools/analysis.py` | Removed |
| Scoring | Priorities existed only for issues that someone had investigated by hand | `services/rhd.py` | All open issues are triaged |
| Security | Ordinary words raised security alarms | `services/issue_analysis.py` | Weighted patterns that respect negation |
| Privacy | Private repositories were labelled `READ_ONLY_PUBLIC` | `services/rhd.py` | Correct label |
| Approvals | "No action" entries filled the queue | `services/action_recommendations.py` | Hidden from the queue |
| API | Every analysis error became status 422 | `api/routes/workspace_v5.py` | Status and message match the cause |
| Runtime | A scheduled refresh blocked all requests and stopped at the first failure | `services/scheduler.py` | Runs in a thread, one repository at a time |
| Database | Migrated databases lacked indexes that the models declare | `alembic/versions/` | Added in `0009_repository_depth` |
| Frontend | New conversation, search, attach, repository switch, voice and several sidebar rows did nothing | `components/workspace/` (removed) | Every visible control works. Attach and voice were removed, because nothing processed them |
| Frontend | Invented conversations such as "PR #42 Analysis" appeared when there was no data | `components/workspace/` (removed) | Removed. An empty install shows the setup steps |
| Frontend | More than 21 navigation items, many opening the same page | `components/ui/sidebar.tsx` (removed) | 11 pages. Old addresses redirect |
| Frontend | A diagram was inserted as raw HTML | `components/platform/` (removed) | Drawn by React. Repository text is never treated as markup |
| Containers | Migrations were missing from the image, database ports were open to the network, and the web app's API address was set too late to have an effect | `backend/Dockerfile`, `docker-compose.production.yml`, `frontend/Dockerfile` | Fixed. The compose file validates, but the images were not built here |
| Windows | `Start-Process npm` can fail on Windows, and stopping could leave the API running | `scripts/start-dev.ps1`, `stop-dev.ps1` | Rewritten. Run on Windows 11 with PowerShell 5.1 |

## Low

| Finding | Where | Now |
| --- | --- | --- |
| No dark theme, no phone menu, no visible keyboard focus in places | `frontend/` | Fixed, browser tested |
| A fixed demo repository in screens | `frontend/` | Removed |
| Issues were listed oldest first | `api/routes/issues.py` | Sorted by priority |
| Redis was started but never used | `docker-compose.production.yml` | Removed. The queue uses PostgreSQL |
| The browser tests only checked that pages open | `frontend/tests/e2e/` | Replaced by the full user flow |
| CI had no browser, PostgreSQL or migration job | `.github/workflows/ci.yml` | Added, but not run on GitHub yet |
| Unused modules and placeholder packages | `backend/app/core/`, `backend/app/schemas/` | Removed |
| No request size limit or security headers | `main.py` | Added, tested |
| The audit log could be edited without a trace | `services/audit.py` | Entries are chained by hash. Removing the newest entries, or rebuilding the whole log, is still not detectable |
| The upload had no dotfiles, so the frontend image could not be built from it | Repository root | Restored from the public repository |
| AWS Terraform is a skeleton | `infrastructure/terraform/aws/` | Unchanged, and documented as a skeleton |
| Documents contradicted each other and the code | `README.md`, `AGENTS.md`, `docs/` | Rewritten or marked as historical |

## Second check of the improved copy

After the rebuild, the improved copy was attacked and used with live data. It had these problems, which the first audit and the tests on synthetic data had missed. All are fixed, and each has a test unless noted.

| Severity | Problem in the improved copy | How it was found | Now |
| --- | --- | --- | --- |
| High | Another website could start work, or approve an action, on a local install. The browser hides the reply from that site but still sends the request | Attack test | Refused by origin |
| High | Switching an install with private repositories to public mode showed them to every visitor | Attack test over 30 routes | One filter on every database read |
| High | A repository that turned private stayed visible, and a server token would have kept reading it | Attack test | Checked before each refresh, then hidden |
| High | Two approvals sent at the same moment posted the comment twice | Two threads at once | Claimed in the database first |
| High | Open issues and pull requests were missed on busy repositories, because closed ones used up the limit. On `psf/requests` 76 of 179 open issues and 31 of 85 open pull requests were read | Windows run on `psf/requests` | Open work is read first. All 179 and 85 were read |
| High | The source download always failed, because the redirect carried the wrong `Host` header. The app then read 40 files one by one | Windows run on `psf/requests` | All 85 files read |
| Medium | A key pasted into an issue was stored and shown again | Attack test | Masked before storing, and flagged |
| Medium | The size limit did not apply when a request declared no size | Attack test | Limited while reading |
| Medium | Folder scanning was possible in public mode on an own server | Attack test | Refused |
| Medium | Public writes could be allowed without any sign-in | Attack test | The server refuses to start like that |
| Medium | Duplicate groups chained unrelated issues together | Reading the answers for `psf/requests` | Every member has to resemble the others, and words that are common in the repository count less |
| Medium | "How are redirects handled?" led to a changelog from 2011 | Reading the answers | Code comes before tests and changelogs |
| Medium | A version that worked ("fine in v1.1.0") was reported as the start of a problem | Reading the answers for RepoGuardian-Demo | Ignored |
| Medium | Only 50 pull requests were counted | Reading the answers | All open ones |
| Medium | The answer about waiting approvals had no sources | Evaluation | Lists each action with its issue |
| Medium | "Which languages make up most of it?" was refused as a request to invent evidence | New questions | Answered |
| Low | Every release answer showed an empty drawing, and a drawing saved from the chat contained the word "undefined" | Click test | Fixed |
| Low | The weekly brief lost its title while loading or after an error | State test | Fixed |
| Low | Wrong plurals such as "1 commits", and "refer to each other" for a link in one direction | Reading the answers | Fixed |
| High | The page that the start script opens never finished loading. The development server refuses its own scripts for an address it was not told about, and the browser tests started it in another way | Second Windows run | Address allowed, and the tests start it the same way |
| Medium | Comparing issues read the same text about 150,000 times, so `psf/requests` took over a minute longer and the app did not answer meanwhile | Second Windows run | Read once per issue |
| Medium | "0.60 seconds" and "TLS 1.3" counted as releases, and "csrf token" in pasted code as a security report. One such issue was listed first | Checking 99 statements against GitHub | Only released versions and release wording count, and pasted code is ignored |
| Medium | "What broke after v1.2.0?" missed the commit that landed just before the report | Checking statements | Uses the wording of the named reports |
| High | A question asked while another repository was being read could fail with "database is locked" | Fifth Windows run | Saved before GitHub is read, and SQLite waits. Reproduced and tested |
| High | The Issues page counted 116 of 196 open issues of `httpie/cli`, because it received only the 200 newest rows | A screenshot for the final report | Every synced issue and pull request is listed |
| Medium | Pull requests whose files were not read were rated by single words in the description. "Co-Authored-By" counted as authentication | Checking `httpie/cli` | Title only, and up to 100 pull requests are read when signed in |
| Medium | Short but complete reports were listed as lacking details, and clear security reports were missed | Checking `httpie/cli` | Concrete evidence and maintainers' labels decide, and more wording is recognized |
| Medium | Loosely similar issues raised the priority of each other | Checking `psf/requests` | Only close matches count |
| Low | Sample applications counted as authentication code and as entry points | Checking `expressjs/express` | Ignored |
| Low | "27 pull requests merged since" when only part of the history was read, line counts one too high, `requirements-dev.txt` ignored, and "the riskiest" when most changed files were unread | Checking statements | Each says what was read and counted |
| Low | Starting twice on Windows blamed "that program" even when it was RepoGuardian itself | Windows run | Says that it is already running. Not covered by an automated test |

## Known limits that remain

- There are no user accounts or roles. One shared token protects one install.
- GitHub App sign-in is not implemented. Use the GitHub CLI or a token.
- Search matches words, not meaning. There is no embedding model or vector search.
- The priority, risk and health rules are conventions. They were checked on a synthetic sample and compared with GitHub on four real repositories, not validated by the maintainers of real projects.
- Text from issues and code is quoted in answers. Patterns that try to give instructions are flagged, but no pattern list is complete.
