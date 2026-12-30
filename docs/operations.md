# Operations

| Check | Address |
| --- | --- |
| Is the API alive | `GET /health` |
| Can it reach the database | `GET /readiness` |
| Providers, writes, webhooks, background jobs | `GET /api/system/status` |
| GitHub access and remaining requests | `GET /api/system/github`, not in public mode |
| Is the audit log intact | `GET /api/audit-log/verify` |

## Switches

| Goal | Setting |
| --- | --- |
| Stop all GitHub writes | `GITHUB_WRITE_MODE=disabled` |
| Stop using language models | `AI_PROVIDER_MODE=deterministic` |
| Tighten public limits | `RATE_LIMIT_EXPENSIVE_MAX_REQUESTS=3` |
| Require a token | `API_ACCESS_TOKEN` |

Restart the API after a change.

## Common situations

- **An analysis failed.** Its stage and reason are shown in the app. Start it again. Finished stages are not lost.
- **GitHub limit reached.** The message says when to try again. A signed-in account has a much higher limit.
- **Update.** Back up the database, run `alembic upgrade head`, then deploy the API and after it the web app.
- **Going back.** Deploy the earlier commit. Downgrade the database only after testing it on a copy.

Not included: metrics, alerts and automatic backups.
