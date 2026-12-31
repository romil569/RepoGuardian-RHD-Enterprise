"""Workspace lists: repositories, conversations and what this installation can do."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import ConversationMessage, ModelProviderTelemetry, PublicSession, Repository, RHDAgentRun
from app.platform.model_gateway import get_gateway
from app.services.rhd import repo_summary
from app.services.sessions import client_key


def workspace_summary(db: Session, client: str | None = None) -> dict[str, object]:
    repositories = db.query(Repository).order_by(Repository.last_synced_at.desc().nullslast(), Repository.id.desc()).limit(50).all()
    gateway = get_gateway()
    active = gateway.active_provider()
    tokens = db.query(func.sum(ModelProviderTelemetry.tokens)).scalar()
    return {
        "hero": {"title": "RHD", "subtitle": "Repository Health Director", "prompt": "What would you like to know about this repository?", "placeholder": "Ask about the code, issues, pull requests or releases"},
        "repositories": [repo_summary(db, repo) for repo in repositories],
        "conversations": conversation_history(db, 12, client),
        "usage": {
            "questions_asked": db.query(func.count(ConversationMessage.id)).filter(ConversationMessage.role == "user").scalar() or 0,
            "agent_runs": db.query(func.count(RHDAgentRun.id)).scalar() or 0,
            "model_calls": db.query(func.count(ModelProviderTelemetry.id)).scalar() or 0,
            "llm_tokens": tokens,
            "token_usage_label": "No language model in use" if active == "deterministic" else "Tokens reported by the provider",
            "provider": f"{active}/{gateway.providers[active].model}",
        },
        "capabilities": capability_status(),
    }


def _visible(query: Any, client: str | None) -> Any:
    """On a public deployment each browser sees only the conversations it started."""
    if not settings.public_analysis_mode:
        return query
    return query.filter(PublicSession.metadata_json["client"].as_string() == (client_key(client) or "none"))


def conversation_history(db: Session, limit: int = 20, client: str | None = None, search: str | None = None, repository_id: int | None = None) -> list[dict[str, object]]:
    asked = db.query(ConversationMessage.session_id).filter(ConversationMessage.role == "user")
    query = _visible(db.query(PublicSession), client).filter(PublicSession.id.in_(asked))
    if repository_id:
        query = query.filter(PublicSession.repository_id == repository_id)
    if search and search.strip():
        pattern = "%" + search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        by_text = db.query(ConversationMessage.session_id).filter(ConversationMessage.content.ilike(pattern, escape="\\"))
        by_repo = db.query(Repository.id).filter(Repository.full_name.ilike(pattern, escape="\\"))
        query = query.filter(or_(PublicSession.id.in_(by_text), PublicSession.repository_id.in_(by_repo), PublicSession.metadata_json["title"].as_string().ilike(pattern, escape="\\")))
    sessions = query.order_by(PublicSession.updated_at.desc()).limit(limit).all()
    names = dict(db.query(Repository.id, Repository.full_name).all())
    rows = []
    for session in sessions:
        first = db.query(ConversationMessage.content).filter_by(session_id=session.id, role="user").order_by(ConversationMessage.id).limit(1).scalar()
        rows.append(
            {
                "id": session.id,
                "repository_id": session.repository_id,
                "repository": names.get(session.repository_id, "Unknown repository"),
                "title": (session.metadata_json or {}).get("title") or (first or "Conversation")[:60],
                "updated_at": session.updated_at,
                "message_count": db.query(func.count(ConversationMessage.id)).filter_by(session_id=session.id).scalar() or 0,
                "preview": first,
            }
        )
    return rows


def find_conversation(db: Session, conversation_id: str, client: str | None) -> PublicSession | None:
    return _visible(db.query(PublicSession), client).filter(PublicSession.id == conversation_id).one_or_none()


def conversation_detail(db: Session, session: PublicSession) -> dict[str, object]:
    repo = db.get(Repository, session.repository_id)
    messages = db.query(ConversationMessage).filter_by(session_id=session.id).order_by(ConversationMessage.id).limit(400).all()
    return {
        "id": session.id,
        "repository_id": session.repository_id,
        "repository": repo.full_name if repo else None,
        "title": (session.metadata_json or {}).get("title") or next((item.content[:60] for item in messages if item.role == "user"), "Conversation"),
        "updated_at": session.updated_at,
        "messages": [{"id": item.id, "role": item.role, "content": item.content, "answer": (item.metadata_json or {}).get("answer"), "job_id": (item.metadata_json or {}).get("job_id"), "created_at": item.created_at} for item in messages],
    }


def capability_status() -> dict[str, object]:
    """Only what exists. A feature that is not built is reported as unavailable."""
    return {
        "voice": {"input": "NOT_AVAILABLE", "output": "NOT_AVAILABLE", "cloud_required": False, "notes": "Voice is not part of this version."},
        "multimodal": {"status": "NOT_AVAILABLE", "notes": "Images are not analyzed in this version."},
        "attachments": {"supported": [], "status": "NOT_AVAILABLE", "notes": "Files cannot be attached. Evidence comes from the connected repository."},
        "architecture_visuals": {"engine": "import_graph", "export": ["svg", "mermaid"]},
        "exports": ["markdown"],
        "language_model": get_gateway().active_provider(),
    }
