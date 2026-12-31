from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.db.models import ConversationMessage, PublicSession
from app.services.security_intelligence import without_secrets


def client_key(client: str | None) -> str | None:
    """Stored form of the browser's random id. Hashing keeps the id itself out of the database."""
    return hashlib.sha256(client.encode("utf-8")).hexdigest()[:32] if client else None


def ensure_public_session(db: Session, repository_id: int, session_id: str | None = None, client: str | None = None) -> PublicSession:
    if session_id:
        existing = db.get(PublicSession, session_id)
        if existing and existing.repository_id == repository_id:
            return existing
    key = client_key(client)
    session = PublicSession(id=str(uuid.uuid4()), repository_id=repository_id, metadata_json={"client": key} if key else {}, created_at=datetime.now(UTC), updated_at=datetime.now(UTC))
    db.add(session)
    db.flush()
    return session


def record_message(db: Session, session_id: str, repository_id: int, role: str, content: str, metadata: dict[str, Any] | None = None) -> None:
    db.add(ConversationMessage(session_id=session_id, repository_id=repository_id, role=role, content=without_secrets(content), metadata_json=metadata or {}, created_at=datetime.now(UTC)))
    session = db.get(PublicSession, session_id)
    if session:
        session.updated_at = datetime.now(UTC)


# The only facts carried from one question to the next.
CONTEXT_KEYS = ("last_intent", "last_issue", "last_pull_request")


def session_context(session: PublicSession, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    stored = dict(session.metadata_json or {})
    stored |= {key: value for key, value in (extra or {}).items() if key in CONTEXT_KEYS and (value is None or isinstance(value, (str, int)))}
    session.metadata_json = stored
    return {key: stored.get(key) for key in CONTEXT_KEYS} | {"session_id": session.id, "repository_id": session.repository_id}
