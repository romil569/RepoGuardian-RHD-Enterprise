# Implementation roadmap

Status on 30 December 2026.

## Done

| Stage | Result | Checked by |
| --- | --- | --- |
| Baseline | 78 backend tests, frontend lint, type check and build, and MCP checks passed before any change | Run on the uploaded copy. The old browser tests were not run |
| Audit | [COMPREHENSIVE_PROJECT_AUDIT.md](COMPREHENSIVE_PROJECT_AUDIT.md) | Reading and running the code |
| Backend | GitHub reader, resumable analysis, search, triage, answers with sources, model gateway, agents, access control | 194 tests passed |
| Database | Migration `0009_repository_depth` | Up, down and up again on SQLite and PostgreSQL 16. The product flow (20 tests) passed on PostgreSQL |
| Evaluation | Labelled synthetic sample and failure cases | [evaluation.md](evaluation.md) |
| Frontend | New design, 11 pages, light and dark themes, phone to wide desktop | 29 browser tests passed. 4 more are skipped at screen sizes they do not apply to |
| MCP server | 13 tools | Type check, and one test against a stand-in and against the real API |
| Windows scripts | Start, stop, doctor | Run in PowerShell 7 on Linux with stand-ins for Windows commands. Not run on Windows |
| Containers | Compose file, images, worker | Compose file validates. The API and worker commands ran without containers. Images not built |
| Agensi skill | Package ready for manual upload | [AGENSI_REQUIREMENTS_MAPPING.md](AGENSI_REQUIREMENTS_MAPPING.md) |

## Next, in this order

1. **Try it on Windows.** Follow [LOCAL_SETUP_GUIDE.md](LOCAL_SETUP_GUIDE.md) and analyze `romil569/RepoGuardian-Demo`. This is the first test of the new application against the live GitHub API.
2. **Let CI run.** Push to a branch and read the results of the new PostgreSQL, browser and container jobs.
3. **Update the public deployment.** Run the migration, deploy the API, then deploy the web app. The order matters, see [deployment-managed-cloud.md](deployment-managed-cloud.md).
4. **Look at the open dependency pull requests** 4 (TypeScript 7) and 9 (ESLint 10). Both are major versions, and their frontend checks were reported as failing.

## Later, only if needed

| Item | Why it waits |
| --- | --- |
| Labels from real repositories for the evaluation | Needed before any claim about accuracy on real projects |
| Meaning-based search with an embedding model | Would help questions that use other words than the source. Needs a measured gain over the current search |
| User accounts and roles | Needed before several people share one install |
| GitHub App sign-in | Needed before organizations install it |
| Backups, monitoring and alerts | Needed before production use |
