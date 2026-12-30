# Deployment

| Way | State |
| --- | --- |
| Own computer | See [LOCAL_SETUP_GUIDE.md](LOCAL_SETUP_GUIDE.md) |
| Containers on one machine | Images built and run together on Linux, with one real analysis. Docker Desktop not tested |
| Vercel and Neon | An earlier version runs there. See [deployment-managed-cloud.md](deployment-managed-cloud.md) |
| Render | Configuration only. See [deploy-render.md](deploy-render.md) |
| AWS | Terraform skeleton without resources |

## Containers

```bash
cp .env.example .env        # set POSTGRES_PASSWORD
docker compose -f docker-compose.production.yml up --build
```

This starts PostgreSQL, the API, the worker and the web app. The API updates the database tables at start. All ports are open to this machine only.

Before others can reach it:

- Put a reverse proxy with HTTPS in front.
- Set `API_ACCESS_TOKEN`, `TRUSTED_HOSTS` and `FRONTEND_URL`.
- Set `NEXT_PUBLIC_API_URL` to the public API address, then rebuild the web image. The address is fixed at build time.
- Set `TRUST_PROXY_HEADERS=true` only if the proxy overwrites `X-Forwarded-For`.

The containers cannot use your GitHub CLI login. Give them a read-only `GITHUB_TOKEN`.
