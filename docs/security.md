# Security

What protects an install, what does not, and where to find it in the code. Everything in the table has an automated test unless it says otherwise.

| Topic | What happens | Code |
| --- | --- | --- |
| Sign-in | Optional shared token, `API_ACCESS_TOKEN`. Every route except liveness checks and webhooks needs it. There are no user accounts or roles | `backend/app/main.py` |
| Host names | A local install answers only to `localhost` and `127.0.0.1`, which stops DNS rebinding | `core/config.py` |
| Browser origins | Only the configured web address. A request that changes something is refused when another website sends it | `main.py` |
| Rate limits | In public mode, per visitor address. Forwarded addresses count only behind a trusted proxy | `services/rate_limit.py` |
| Request size | 1 MB, webhooks 5 MB, also when no size is declared | `main.py` |
| GitHub token | Stays on the server and is sent only to GitHub. The browser never receives it | `github/client.py` |
| Outgoing requests | Repository names are validated, and the GitHub address is fixed. The token does not follow redirects to other hosts | `github/client.py`, `services/rhd.py` |
| Webhooks | Need a valid `X-Hub-Signature-256`. Without a secret they are refused. The content only triggers a refresh, it is never stored as fact | `api/routes/github_webhook.py` |
| GitHub writes | Off by default. When on: one allowed repository, comments and known labels only, a person's approval, no repeats. An approved action is claimed in the database first, so two clicks send it once | `services/action_recommendations.py` |
| Tools and agents | Read-only towards GitHub. A caller cannot approve its own request | `platform/tool_registry.py` |
| Text from repositories | Treated as data. Known secret patterns are masked before anything is stored: issues, comments, commits, the search index, conversations, model requests and the audit log. An issue that contains a real-looking key is flagged. Text that looks like instructions is flagged. The web app never renders it as HTML | `services/security_intelligence.py` |
| Language model output | Used only to rephrase, and to pick one analysis from a fixed list when a question is unclear. Text is dropped when it cites an unknown source or contains a number that the evidence does not | `services/answers.py` |
| Code | The analysis reads it and never runs it | `services/source_analysis.py` |
| HDR | The model reads, searches and edits inside one chosen folder. It has no shell, network or git. Tests run only after your yes, and each commit needs its own yes. Code from the model that starts programs, uses the network, deletes files or writes outside the project is refused, and so is a new file that would replace a Python module. This is a filter, not a sandbox | `services/hdr_tools.py`, `hdr-skill/scripts/` |
| Audit log | Secrets are masked, and entries are chained by hash, so edits are found | `services/audit.py` |
| Public mode | Private repositories, tool execution, folder scans, writes and deletion are refused. One filter on the database session hides private repositories that were stored earlier, or that turned private later. Visitors see only their own conversations | `db/visibility.py`, `api/deps.py` |

## Limits

- The visitor id in public mode separates people. It is not a login, and someone who learns an id can read those conversations.
- The audit log cannot show that its newest entries were removed, or that the whole log was rebuilt. Keep an outside copy if that matters.
- Data that was stored before 30 December 2026 is masked when the repository is refreshed. Masking does not remove a key from GitHub, so revoke it.
- Masking and instruction detection use patterns. They miss what the patterns do not describe.
- The approver is recorded as `local-maintainer`, because there are no accounts.
- Stored data is not encrypted by the application. Use disk encryption.
- Dependencies are watched by Dependabot. On 31 December 2026, `npm audit` (web app and MCP server) and `pip-audit` (backend) reported no known problems. New ones can appear any day.
- There was no outside review or penetration test.
