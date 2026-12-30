# Render

`render.yaml` describes the API as a Render web service. It was not deployed in this work.

1. Create a PostgreSQL database and set `DATABASE_URL`.
2. Set `FRONTEND_URL`, `CORS_ORIGINS` and any optional keys.
3. Create the service from the repository. It runs `alembic upgrade head` before it starts, and the health check is `/health`.

The file sets the public read-only mode. Redis is not needed.
