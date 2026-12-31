from __future__ import annotations

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.models import Commit, IndexedDocument, Issue, PullRequest, Release, Repository

MODELS = {"ISSUE": Issue, "PULL_REQUEST": PullRequest, "RELEASE": Release, "COMMIT": Commit}


def verify_evidence_source(db: Session, repository_id: int, source_type: str, source_id: int) -> bool:
    kind = source_type.upper()
    if kind in {"CODE", "DOC"}:
        return db.query(IndexedDocument.id).filter(IndexedDocument.repository_id == repository_id, func.upper(IndexedDocument.source_type) == kind, IndexedDocument.source_id == source_id).first() is not None
    if kind == "REPOSITORY":
        return source_id == repository_id and db.get(Repository, repository_id) is not None
    model = MODELS.get(kind)
    return bool(model) and db.query(model.id).filter_by(repository_id=repository_id, id=source_id).first() is not None


def filter_valid_evidence(db: Session, evidence: list[dict[str, object]]) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    valid: list[dict[str, object]] = []
    rejected: list[dict[str, object]] = []
    for item in evidence:
        ok = verify_evidence_source(db, int(item["repository_id"]), str(item["source_type"]), int(item["source_id"]))
        (valid if ok else rejected).append(item)
    return valid, rejected
