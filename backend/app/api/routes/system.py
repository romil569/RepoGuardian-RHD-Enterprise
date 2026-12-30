from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import text

from app.api.deps import block_in_public_mode
from app.core.config import settings
from app.db.session import engine
from app.github.client import github_access_status
from app.platform.deployment import queue_runtime_check
from app.platform.model_gateway import get_gateway
from app.services.job_runner import runner

router = APIRouter()


def _database() -> str:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return "ok"
    except Exception:
        return "unavailable"


@router.get("/status")
def system_status() -> dict[str, object]:
    gateway = get_gateway()
    active = gateway.active_provider()
    configured = [name for name in gateway.priority if name != "deterministic" and gateway._configured(name)]
    writes = settings.github_write_mode == "enabled" and (not settings.public_analysis_mode or settings.enable_public_write_actions)
    return {
        "backend": "ok",
        "database": _database(),
        "database_kind": "postgresql" if settings.database_url.startswith("postgresql") else "sqlite",
        "app_env": settings.app_env,
        "demo_repository": settings.demo_github_repository,
        "data_backend": settings.data_backend,
        "vector_backend": "none",
        "search": "BM25 and TF-IDF in the application. No vector database or embedding model is used.",
        "frontend_runtime": "Vercel" if settings.is_managed_cloud else "Local Next.js",
        "backend_runtime": "Vercel Python Serverless" if settings.is_serverless else "FastAPI",
        "queue_backend": settings.queue_backend,
        "queue": queue_runtime_check().detail,
        "background_jobs": "running" if runner.running else "on_request" if settings.is_serverless else "off",
        "rhd_status": "active",
        "mode": "PUBLIC_READ_ONLY" if settings.public_analysis_mode else "PRIVATE_WORKSPACE",
        "access_token_required": bool(settings.api_access_token),
        "ai_provider": active,
        "ai_model": gateway.providers[active].model,
        "ai_provider_mode": settings.ai_provider_mode,
        "ai_providers_configured": configured,
        "live_ai_provider": active if active != "deterministic" else "failing" if configured else "not_configured",
        "deterministic_intelligence": "active",
        "github_writes": "enabled_with_approval" if writes else "disabled",
        "write_repository": settings.allowed_write_repository if writes else None,
        "webhooks": "signed" if settings.github_webhook_secret else "unsigned_allowed" if settings.allow_unsigned_webhooks else "off",
    }


@router.get("/github", dependencies=[Depends(block_in_public_mode)])
def github_status() -> dict[str, Any]:
    """Makes one call to GitHub, so it is separate from the fast status above."""
    return github_access_status()
