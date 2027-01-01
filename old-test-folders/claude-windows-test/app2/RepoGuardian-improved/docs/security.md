# Security

What protects an install, what does not, and where to find it in the code. Everything in the table has an automated test unless it says otherwise.

| Topic | What happens | Code |
| --- | --- | --- |
| Sign-in | Optional shared token, `API_ACCESS_TOKEN`. Every route except liveness checks and webhooks needs it. There are no user accounts or roles | `backend/app/main.py` |
| Host names | A local install answers only to `localhost` and `127.0.0.1`, which stops DNS rebinding | `core/config.py` |
| Browser origins | Only the configured web address | `main.py` |
| Rate limits | In public mode, per visitor address. Forwarded addresses count only behind a trusted proxy | `services/rate_limit.py` |
| Request size | 1 MB | `main.py` |
| GitHub token | Stays on the server and is sent only to GitHub. The browser never receives it | `github/client.py` |
| Outgoing requests | Repository names are validated, and the GitHub address is fixed. The token does not follow redirects to other hosts | `github/client.py`, `services/rhd.py` |
| Webhooks | Need a valid `X-Hub-Signature-256`. Without a secret they are refused. The content only triggers a refresh, it is never stored as fact | `api/routes/github_webhook.py` |
| GitHub writes | Off by default. When on: one allowed repository, comments and known labels only, a person's approval, no repeats | `services/action_recommendations.py` |
| Tools and agents | Read-only towards GitHub. A caller cannot approve its own request | `platform/tool_registry.py` |
| Text from repositories | Treated as data. Known secret patterns are masked in the search index, model requests and audit log. Text that looks like instructions is flagged. The web app never renders it as HTML | `services/security_intelligence.py` |
| Language model output | Used only to rephrase. It is dropped when it cites an unknown source or contains a number that the evidence does not | `services/answers.py` |
| Code | Read, never executed | `services/source_analysis.py` |
| Audit log | Secrets are masked, and entries are chained by hash, so edits are found | `services/audit.py` |
| Public mode | Private repositories, tool execution, writes and deletion are refused. Visitors see only their own conversations | `api/deps.py` |

## Limits

- The visitor id in public mode separates people. It is not a login, and someone who learns an id can read those conversations.
- The audit log cannot show that its newest entries were removed, or that the whole log was rebuilt. Keep an outside copy if that matters.
- The original text of issues and comments is stored unmasked, as it is on GitHub.
- Masking and instruction detection use patterns. They miss what the patterns do not describe.
- The approver is recorded as `local-maintainer`, because there are no accounts.
- Stored data is not encrypted by the application. Use disk encryption.
- Dependencies are watched by Dependabot. No full dependency audit was done in this work.
- There was no outside review or penetration test.
