from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.db.models import AuditLogEvent
from app.db.visibility import INCLUDE_PRIVATE
from app.services.security_intelligence import redact_untrusted_text

ALLOWED_AUDIT_EVENTS = {
    "REPOSITORY_CONNECTED",
    "REPOSITORY_SYNCED",
    "INVESTIGATION_STARTED",
    "INVESTIGATION_COMPLETED",
    "RECOMMENDATION_CREATED",
    "RECOMMENDATION_APPROVED",
    "RECOMMENDATION_REJECTED",
    "GITHUB_ACTION_EXECUTED",
    "GITHUB_ACTION_FAILED",
    "POLICY_BLOCKED_ACTION",
    "FEEDBACK_SUBMITTED",
    "SETTINGS_CHANGED",
    "RHD_REPOSITORY_ONBOARDED",
    "RHD_QUERY_ANSWERED",
    "ANALYSIS_COMPLETED",
    "ANALYSIS_FAILED",
    "REPOSITORY_DELETED",
    "CONVERSATION_DELETED",
    "HDR_MODE_CHANGED",
    "HDR_HANDOFF_CREATED",
    "HDR_HANDOFF_FAILED",
    "HDR_CONNECTED",
    "HDR_FIXES_APPROVED",
    "HDR_COMMIT_APPROVED",
    "HDR_COMMIT_UNDONE",
    "HDR_COMMIT_REDONE",
    "REPORT_IMPORTED",
    "REPORT_DELETED",
}

SENSITIVE_WORDS = {"token", "secret", "password", "api_key", "authorization", "cookie"}


REFERENCES = ("repository_id", "issue_id", "investigation_id", "action_recommendation_id")


def _sanitize(value: Any, key: str = "") -> Any:
    if any(word in key.lower() for word in SENSITIVE_WORDS):
        return "[redacted]"
    if isinstance(value, dict):
        return {str(name): _sanitize(item, str(name)) for name, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_sanitize(item) for item in value]
    if isinstance(value, str):
        safe = str(redact_untrusted_text(value)["redacted_text"])
        return safe[:500] + "..." if len(safe) > 500 else safe
    return value


def sanitize_metadata(metadata: dict[str, Any] | None) -> dict[str, Any]:
    return _sanitize(metadata or {})


def _event_hash(event: AuditLogEvent) -> str:
    created = event.created_at.replace(tzinfo=UTC) if event.created_at.tzinfo is None else event.created_at.astimezone(UTC)
    material = [event.previous_hash, event.actor, event.event_type, event.safe_summary, event.metadata_json, created.isoformat()]
    return hashlib.sha256(json.dumps(material, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def verify_audit_chain(db: Session) -> dict[str, object]:
    """Recompute every hash. Finds edited events and events removed from the middle.

    It cannot notice that the newest events were cut off, or that somebody with
    database access rebuilt the whole chain. That needs a copy kept elsewhere.
    """
    seen: set[str] = set()
    altered: list[int] = []
    checked = legacy = 0
    for event in db.query(AuditLogEvent).execution_options(**INCLUDE_PRIVATE).order_by(AuditLogEvent.id):
        if event.event_hash is None:
            legacy += 1
            continue
        checked += 1
        refs = (event.metadata_json or {}).get("refs") or {}
        # A deleted repository clears the link, which is allowed. A changed link is not.
        moved = any(getattr(event, name) is not None and getattr(event, name) != refs.get(name) for name in REFERENCES)
        if _event_hash(event) != event.event_hash or moved or (event.previous_hash and event.previous_hash not in seen):
            altered.append(event.id)
        seen.add(event.event_hash)
    return {"status": "ALTERED" if altered else "INTACT", "checked": checked, "recorded_before_hashing": legacy, "altered_event_ids": altered[:50], "limitation": "Removing the newest events, or rebuilding the whole log, cannot be detected without an outside copy."}


def log_audit_event(
    db: Session,
    event_type: str,
    safe_summary: str,
    *,
    actor: str = "system",
    repository_id: int | None = None,
    issue_id: int | None = None,
    investigation_id: int | None = None,
    action_recommendation_id: int | None = None,
    metadata: dict[str, Any] | None = None,
) -> AuditLogEvent:
    if event_type not in ALLOWED_AUDIT_EVENTS:
        raise ValueError(f"Unsupported audit event type: {event_type}")
    db.flush()
    previous = db.query(AuditLogEvent.event_hash).execution_options(**INCLUDE_PRIVATE).filter(AuditLogEvent.event_hash.isnot(None)).order_by(AuditLogEvent.id.desc()).limit(1).scalar()
    refs = {"repository_id": repository_id, "issue_id": issue_id, "investigation_id": investigation_id, "action_recommendation_id": action_recommendation_id}
    event = AuditLogEvent(
        repository_id=repository_id,
        issue_id=issue_id,
        investigation_id=investigation_id,
        action_recommendation_id=action_recommendation_id,
        actor=actor[:255],
        event_type=event_type,
        safe_summary=str(_sanitize(safe_summary))[:1000],
        metadata_json=sanitize_metadata(metadata) | {"refs": {name: value for name, value in refs.items() if value is not None}},
        created_at=datetime.now(UTC),
        previous_hash=previous,
    )
    event.event_hash = _event_hash(event)
    db.add(event)
    return event


def audit_event_dict(event: AuditLogEvent) -> dict[str, object]:
    return {
        "id": event.id,
        "repository_id": event.repository_id,
        "issue_id": event.issue_id,
        "investigation_id": event.investigation_id,
        "action_recommendation_id": event.action_recommendation_id,
        "actor": event.actor,
        "event_type": event.event_type,
        "safe_summary": event.safe_summary,
        "metadata": {key: value for key, value in (event.metadata_json or {}).items() if key != "refs"},
        "created_at": event.created_at,
    }
