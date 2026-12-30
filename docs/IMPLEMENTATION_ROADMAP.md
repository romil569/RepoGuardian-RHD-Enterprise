# Implementation roadmap

Status on 30 December 2026.

## Done

| Stage | Result | Checked by |
| --- | --- | --- |
| Baseline | 78 backend tests, frontend lint, type check and build, and MCP checks passed before any change | Run on the uploaded copy. The old browser tests were not run |
| Audit | [COMPREHENSIVE_PROJECT_AUDIT.md](COMPREHENSIVE_PROJECT_AUDIT.md) | Reading and running the code |
| Backend | GitHub reader, resumable analysis, search, triage, answers with sources, model gateway, agents, access control | 401 tests passed |
| Database | Migrations `0009_repository_depth` and `0010_hdr_preferences` | Up, down and up again on SQLite and PostgreSQL 16. The product flow, attack and access tests (49) and the HDR handoff tests (20) passed on PostgreSQL |
| Evaluation | Labelled synthetic sample and failure cases | [evaluation.md](evaluation.md) |
| Frontend | New design, 12 pages, light and dark themes, phone to wide desktop | 104 browser tests passed, including one that clicks every control. 4 more are skipped at screen sizes they do not apply to |
| HDR | Claude Code plugin that plans and fixes chosen findings, [hdr.md](hdr.md) | 30 tests, and one run up to the plan on Windows 11 |
| MCP server | 13 tools | Type check, and one test against a stand-in and against the real API |
| Windows scripts | Start, stop, doctor | Five runs on Windows 11 |
| Containers | Compose file, images, worker | Compose file validates. The API and worker commands ran without containers. Images not built |
| Deep check | 12 attack tests, live analyses of four repositories, every control clicked, new questions | [Second check in the audit](COMPREHENSIVE_PROJECT_AUDIT.md) |
| Agensi skill | Package ready for manual upload | [AGENSI_REQUIREMENTS_MAPPING.md](AGENSI_REQUIREMENTS_MAPPING.md) |

## Next, in this order

1. **Let CI run.** Push to a branch and read the results of the new PostgreSQL, browser and container jobs.
2. **Update the public deployment.** Run the migration, deploy the API, then deploy the web app. The order matters, see [deployment-managed-cloud.md](deployment-managed-cloud.md).
3. **Look at the open dependency pull requests** 4 (TypeScript 7) and 9 (ESLint 10). Both are major versions, and their frontend checks were reported as failing.

## Later, only if needed

| Item | Why it waits |
| --- | --- |
| Marks from the maintainers of real projects | The checks on four real repositories were made by an AI agent. Judgments such as "same bug" need the people who know the code |
| Meaning-based search with an embedding model | Would help questions that use other words than the source. Needs a measured gain over the current search |
| User accounts and roles | Needed before several people share one install |
| GitHub App sign-in | Needed before organizations install it |
| Backups, monitoring and alerts | Needed before production use |
