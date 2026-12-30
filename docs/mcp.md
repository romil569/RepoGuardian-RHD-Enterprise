# MCP server

It lets an MCP client such as Claude Code or Cursor use a running RepoGuardian. It works over stdio and only talks to your own API.

```powershell
cd mcp-server
npm ci
$env:REPOGUARDIAN_API_URL="http://127.0.0.1:8000"
npm start
```

If the API needs a token, set `REPOGUARDIAN_MCP_TOKEN` to its `API_ACCESS_TOKEN`.

## Tools

| Tool | Purpose |
| --- | --- |
| `rhd_list_repositories` | Connected repositories and their ids. Call it first |
| `rhd_search_repository` | Search issues, pull requests, releases, documents and code |
| `rhd_generate_report` | Answer a question with sources |
| `rhd_full_review`, `rhd_health_review`, `rhd_daily_priorities` | Overall state and priorities |
| `rhd_investigate_issue`, `rhd_pr_risk` | One issue, one pull request |
| `rhd_release_readiness`, `rhd_maintenance_review`, `rhd_weekly_brief` | Assessments |
| `rhd_get_review_queue` | Suggestions waiting for a decision |
| `rhd_prepare_action` | Describes a change. It is never executed, and it does not appear under Approvals |

No tool writes to GitHub or approves anything. Some store their result in RepoGuardian.

Resources: `repoguardian://system/status`, `repo://{owner}/{name}/summary`, `repo://{owner}/{name}/health`. Prompts: `rhd-full-review`, `rhd-security-review`, `rhd-release-readiness`, `rhd-engineering-manager-report`.

`npm test` uses a stand-in API. With `REPOGUARDIAN_API_URL` set, it calls every tool on that API instead, including an investigation of issue 9 and pull request 105, so use it only with the synthetic test server (`backend/tests/e2e_server.py`), and connect and analyze the sample repository there first. Otherwise the test stops because there is nothing to read.

It was not yet tried inside a real MCP client, and there is no remote (HTTP) version.
