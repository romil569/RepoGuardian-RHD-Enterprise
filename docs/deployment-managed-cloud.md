# Vercel and Neon

An earlier version of RepoGuardian is deployed at <https://repoguardian-rhd.vercel.app>, with its API at <https://repoguardian-rhd-api.vercel.app>. **The version in this folder has not been deployed.** The live site was not checked or changed in this work.

| Part | Where |
| --- | --- |
| Web app | Vercel project with root `frontend/` |
| API | Vercel Python project with the repository root. Entry point `api/index.py` |
| Database and job queue | Neon PostgreSQL |

There is no background worker on Vercel. An analysis moves forward each time the browser asks for its progress, so it pauses when nobody has the page open.

## Order of an update

1. Back up the database. Run `alembic upgrade head` in `backend/` with the production `DATABASE_URL`. Do not run it on every request.
2. Deploy the API.
3. Deploy the web app. It sends an `X-RepoGuardian-Client` header, which the old API refuses, so it must come second.
4. Run one analysis in a private browser window.

To go back, deploy the previous commit of both projects. The new database columns are optional, so the old version should keep working with them. This was not tested.

## API settings

| Setting | Value |
| --- | --- |
| `DATABASE_URL` | Neon connection string, secret |
| `DEPLOYMENT_MODE` | `MANAGED_CLOUD` |
| `POSTGRES_RUNTIME_MODE` | `managed` |
| `QUEUE_BACKEND` | `postgres` |
| `PUBLIC_ANALYSIS_MODE` | `true` |
| `GITHUB_WRITE_MODE` | `disabled` |
| `ENABLE_PUBLIC_WRITE_ACTIONS` | `false` |
| `ENABLE_STARTUP_SCHEMA_CREATE` | `false` |
| `FRONTEND_URL`, `CORS_ORIGINS` | Address of the web app |
| `GITHUB_TOKEN` | Optional. Use one without access to private repositories |
| `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `OPENAI_API_KEY` | Optional, secret |

`VECTOR_BACKEND` and pgvector are not used by the current search. Existing values do no harm.

## Web app settings

`NEXT_PUBLIC_API_URL` is the address of the API. If it is missing in a Vercel build, the build uses the address above. Never put a secret into a `NEXT_PUBLIC_` setting.
