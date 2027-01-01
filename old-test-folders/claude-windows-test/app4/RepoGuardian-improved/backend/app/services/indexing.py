"""Builds the searchable evidence index of one repository.

History (issues, PRs, releases) and source text are refreshed separately, so syncing
issues never discards the code index. Secrets are redacted before anything is stored
in the index.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func
from sqlalchemy.orm import Session

from app.db.models import Comment, IndexedDocument, Issue, PullRequest, Release
from app.services.security_intelligence import redact_untrusted_text
from app.services.text import vectorize

HISTORY_TYPES = ("issue", "pull_request", "release")
SOURCE_TYPES = ("code", "doc")
TITLE_WEIGHT = 3


def build_document(repository_id: int, source_type: str, source_id: int, title: str, text: str, **fields: Any) -> IndexedDocument:
    safe_title = str(redact_untrusted_text(title)["redacted_text"])[:1024]
    safe_text = str(redact_untrusted_text(text)["redacted_text"])
    vector = vectorize(safe_text)
    for token, count in vectorize(safe_title).items():
        vector[token] = vector.get(token, 0.0) + TITLE_WEIGHT * count
    return IndexedDocument(
        repository_id=repository_id,
        source_type=source_type,
        source_id=source_id,
        title=safe_title,
        text=safe_text,
        token_vector=vector,
        indexed_at=datetime.now(UTC),
        **fields,
    )


def clear_documents(db: Session, repository_id: int, source_types: tuple[str, ...]) -> None:
    db.execute(delete(IndexedDocument).where(IndexedDocument.repository_id == repository_id, func.lower(IndexedDocument.source_type).in_(source_types)))


def index_repository(db: Session, repository_id: int) -> int:
    """Re-index issues, pull requests and releases. Source documents are left alone."""
    clear_documents(db, repository_id, HISTORY_TYPES)
    comments: dict[int, list[str]] = {}
    for issue_id, body in db.query(Comment.issue_id, Comment.body).filter(Comment.repository_id == repository_id).order_by(Comment.created_at):
        if issue_id and body:
            comments.setdefault(issue_id, []).append(body)
    documents = [
        build_document(
            repository_id, "ISSUE", issue.id, issue.title, "\n\n".join([issue.body or "", " ".join(issue.labels or []), *comments.get(issue.id, [])])[:20_000],
            github_number=issue.github_issue_number, source_url=issue.html_url, created_at=issue.created_at, updated_at=issue.updated_at,
        )
        for issue in db.query(Issue).filter_by(repository_id=repository_id)
    ]
    documents += [
        build_document(
            repository_id, "PULL_REQUEST", pr.id, pr.title, "\n\n".join([pr.body or "", *(str(item.get("path")) for item in (pr.files or [])[:100])])[:20_000],
            github_number=pr.github_pr_number, source_url=pr.html_url, created_at=pr.created_at, updated_at=pr.updated_at,
        )
        for pr in db.query(PullRequest).filter_by(repository_id=repository_id)
    ]
    documents += [
        build_document(
            repository_id, "RELEASE", release.id, f"{release.tag} {release.name}" if release.name and release.name != release.tag else release.tag, (release.body or "")[:20_000],
            github_number=None, source_url=release.html_url, created_at=release.published_at, updated_at=release.published_at,
        )
        for release in db.query(Release).filter_by(repository_id=repository_id)
    ]
    db.add_all(documents)
    db.commit()
    return len(documents)
