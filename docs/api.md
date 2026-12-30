# API

The full description, with all fields, is at `/docs` on a running API. When `API_ACCESS_TOKEN` is set, send `Authorization: Bearer <token>`.

| Area | Endpoint | Purpose |
| --- | --- | --- |
| State | `GET /health`, `/readiness`, `/api/system/status`, `/api/system/github` | Checks |
| Analysis | `POST /api/v5/repositories/analyze` | Connect and analyze. Returns a job |
| | `GET /api/v5/jobs/{id}` | Progress |
| Repositories | `GET /api/repositories`, `GET` and `DELETE /api/repositories/{id}` | List, read, remove |
| | `GET /api/repositories/{id}/issues`, `/pull-requests`, `/releases` | Rated lists |
| | `GET /api/repositories/{id}/health`, `/readiness`, `/maintenance`, `/activity`, `/brief/weekly` | Assessments |
| | `GET /api/repositories/{id}/report.md` | Report as Markdown |
| | `POST /api/repositories/{id}/search` | Search |
| Code | `GET /api/v5/repositories/{id}/architecture` | Parts and their imports |
| Questions | `POST /api/rhd/query` | Answer with sources |
| | `GET /api/v5/conversations`, `GET`, `PATCH`, `DELETE` with an id | Conversations |
| Investigation | `POST /api/issues/{id}/investigate` | Check one issue |
| | `POST /api/investigations/{id}/feedback` | Correct a result |
| Pull requests | `GET /api/v4/pr/{repository}/{number}/risk`, `/blast-radius` | Risk and affected files |
| Agents | `POST /api/v4/agent-mesh/run` | Run the read-only agents |
| Approvals | `GET /api/review-queue` | Suggestions |
| | `POST /api/action-recommendations/{id}/approve`, `/reject`, `/execute` | Decide and post |
| Audit | `GET /api/audit-log`, `/api/audit-log/verify` | Events and integrity |
| Tools | `GET /api/platform/tools`, `POST /api/platform/tools/execute` | Used by the MCP server |
| Models | `GET /api/platform/model-gateway` | Provider states |
| Evaluation | `GET /api/evaluation`, `POST /api/evaluation/run` | Quality check |
| Webhooks | `POST /api/github/webhooks` | Signed GitHub events |

Four features have no button in the app and are used through the API: running the agents, affected files of a pull request, feedback on an investigation, and reading a local folder.

Common errors: 401 token missing, 403 not allowed in this mode, 404 not found, 409 wrong state, 413 too large, 422 invalid input, 429 too many requests.
