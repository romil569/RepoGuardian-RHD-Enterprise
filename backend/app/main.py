import asyncio
import hmac
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.routes.evaluation import router as evaluation_router
from app.api.routes.github_webhook import router as github_webhook_router
from app.api.routes.hdr import router as hdr_router
from app.api.routes.health import router as health_router
from app.api.routes.action_recommendations import router as action_recommendations_router
from app.api.routes.analytics import router as analytics_router
from app.api.routes.audit_log import router as audit_log_router
from app.api.routes.issues import router as issues_router
from app.api.routes.investigations import router as investigations_router
from app.api.routes.intelligence_v4 import router as intelligence_v4_router
from app.api.routes.jobs import router as jobs_router
from app.api.routes.platform import router as platform_router
from app.api.routes.repositories import reports_router, router as repositories_router
from app.api.routes.rhd import router as rhd_router
from app.api.routes.settings import router as settings_router
from app.api.routes.system import router as system_router
from app.api.routes.workspace_v5 import router as workspace_v5_router
from app.core.config import settings
from app.db.session import initialize_database
from app.github.client import GitHubServiceError
from app.services import hdr_session
from app.services.github_sync import SyncInProgressError
from app.services.job_runner import runner
from app.services.rate_limit import check_rate_limit
from app.services.scheduler import scheduler


_expensive_paths = ("/sync", "/onboard", "/query", "/investigate", "/analyze", "/connect", "/agent-mesh/run", "/evaluation/run")
MAX_BODY_BYTES = 1_000_000
MAX_WEBHOOK_BYTES = 5_000_000
MAX_REPORT_BYTES = 5_000_000
# Reachable without the access token: liveness checks, and webhooks, which carry their own signature.
_open_paths = ("/health", "/readiness", "/api/github/webhook")
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "cross-origin",
    "Cache-Control": "no-store",
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not settings.is_serverless or settings.enable_startup_schema_create:
        initialize_database()
    if not settings.is_serverless:
        scheduler.start()
    if settings.runs_background_jobs:
        runner.start()
    yield
    await asyncio.to_thread(hdr_session.close_session)  # leaves the clone as it was
    if settings.runs_background_jobs:
        await asyncio.to_thread(runner.stop)
    if not settings.is_serverless:
        await scheduler.stop()


def client_address(request: Request) -> str:
    """The caller's address. Forwarding headers count only behind a proxy that overwrites them."""
    if settings.trust_proxy_headers or settings.is_managed_cloud:
        forwarded = request.headers.get("x-real-ip") or request.headers.get("x-forwarded-for", "").split(",")[0]
        if forwarded.strip():
            return forwarded.strip()[:64]
    return request.client.host if request.client else "unknown"


def _authorized(request: Request) -> bool:
    if not settings.api_access_token or request.method == "OPTIONS" or request.scope["path"].startswith(_open_paths):
        return True
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    return scheme.lower() == "bearer" and hmac.compare_digest(token.strip().encode(), settings.api_access_token.encode())


def _from_another_site(request: Request, allowed_origins: set[str]) -> bool:
    """Browsers name the page that sends a request. CORS hides the reply from it but does not stop the action."""
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return False
    origin = request.headers.get("origin")
    if origin is None:
        return request.headers.get("sec-fetch-site") == "cross-site"
    return origin not in allowed_origins and origin.partition("://")[2] != request.headers.get("host")


async def _body_too_large(request: Request, limit: int) -> bool:
    declared = request.headers.get("content-length", "")
    if declared.isdigit():
        return int(declared) > limit
    if "transfer-encoding" not in request.headers:
        return False
    received = bytearray()
    async for chunk in request.stream():
        received += chunk
        if len(received) > limit:
            return True
    request._body = bytes(received)  # the route reads the body from here
    return False


def create_app() -> FastAPI:
    app = FastAPI(title="RepoGuardian API", version="1.0.0", lifespan=lifespan)

    @app.exception_handler(GitHubServiceError)
    async def github_error(_request: Request, exc: GitHubServiceError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": str(exc), "code": exc.code})

    @app.exception_handler(SyncInProgressError)
    async def sync_in_progress(_request: Request, exc: SyncInProgressError) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(exc), "code": "SYNC_IN_PROGRESS"})

    configured_origins = [item.strip() for item in settings.cors_origins.split(",") if item.strip() and item.strip() != "*"]
    allowed_origins = {settings.frontend_url.rstrip("/"), "http://127.0.0.1:3000", "http://localhost:3000", *configured_origins}

    # Middleware added last runs first: host check, then CORS, then the guard below.
    @app.middleware("http")
    async def guard(request: Request, call_next):
        if _from_another_site(request, allowed_origins):
            return JSONResponse(status_code=403, content={"detail": "Requests from other websites are not accepted", "code": "FOREIGN_ORIGIN"})
        path = request.scope["path"]
        limit = MAX_WEBHOOK_BYTES if path.startswith("/api/github/webhook") else MAX_REPORT_BYTES if path == "/api/reports/import" else MAX_BODY_BYTES
        if await _body_too_large(request, limit):
            return JSONResponse(status_code=413, content={"detail": "The request is too large"})
        if not _authorized(request):
            return JSONResponse(status_code=401, content={"detail": "This API needs an access token", "code": "ACCESS_TOKEN_REQUIRED"}, headers={"WWW-Authenticate": "Bearer"})
        if settings.public_analysis_mode:
            expensive = request.method == "POST" and any(marker in request.scope["path"] for marker in _expensive_paths)
            limit = settings.rate_limit_expensive_max_requests if expensive else settings.rate_limit_max_requests
            scope = "expensive" if expensive else "general"
            if not await asyncio.to_thread(check_rate_limit, f"{client_address(request)}:{scope}", scope, limit):
                return JSONResponse(status_code=429, content={"detail": "Too many requests. Wait a minute and try again", "code": "RATE_LIMITED"}, headers={"Retry-After": str(settings.rate_limit_window_seconds)})
        response = await call_next(request)
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=sorted(allowed_origins),
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-RepoGuardian-Client"],
        expose_headers=["Content-Disposition", "Retry-After"],
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)

    app.include_router(health_router)
    app.include_router(system_router, prefix="/api/system", tags=["system"])
    app.include_router(repositories_router)
    app.include_router(reports_router)
    app.include_router(hdr_router)
    app.include_router(rhd_router)
    app.include_router(platform_router)
    app.include_router(issues_router)
    app.include_router(investigations_router)
    app.include_router(intelligence_v4_router)
    app.include_router(workspace_v5_router)
    app.include_router(jobs_router)
    app.include_router(analytics_router)
    app.include_router(action_recommendations_router)
    app.include_router(audit_log_router)
    app.include_router(settings_router)
    app.include_router(github_webhook_router)
    app.include_router(evaluation_router)

    return app


app = create_app()
