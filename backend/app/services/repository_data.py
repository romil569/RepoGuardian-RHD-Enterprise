"""Recent activity, and removal of one repository's local data."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from app.db import models
from app.db.models import AuditLogEvent, Commit, ConversationMessage, Investigation, Issue, PublicSession, PullRequest, Release, Repository, RHDAgentRun, RHDAgentRunStep
from app.services.hdr_handoff import remove_files
from app.services.hdr_session import close_session
from app.services.issue_analysis import as_utc


def recent_activity(db: Session, repository_id: int, limit: int = 20) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []

    def collect(model: Any, column: Any, kind: str, describe: Any) -> None:
        found = db.query(model).filter(model.repository_id == repository_id, column.isnot(None)).order_by(column.desc()).limit(limit)
        rows.extend({"type": kind, "at": as_utc(getattr(row, column.key)), "url": row.html_url, **describe(row)} for row in found)

    def issue(row: Any) -> dict[str, object]:
        return {"title": row.title, "number": row.github_issue_number, "author": row.author}

    def pull(row: Any) -> dict[str, object]:
        return {"title": row.title, "number": row.github_pr_number, "author": row.author}

    collect(Issue, Issue.created_at, "issue_opened", issue)
    collect(Issue, Issue.closed_at, "issue_closed", issue)
    collect(PullRequest, PullRequest.created_at, "pull_request_opened", pull)
    collect(PullRequest, PullRequest.merged_at, "pull_request_merged", pull)
    collect(Release, Release.published_at, "release", lambda row: {"title": row.name or row.tag, "number": None, "author": None})
    collect(Commit, Commit.committed_at, "commit", lambda row: {"title": (row.message or row.sha).splitlines()[0][:160], "number": None, "author": row.author})
    return sorted(rows, key=lambda row: row["at"], reverse=True)[:limit]


def delete_conversation(db: Session, session: PublicSession) -> None:
    db.execute(delete(ConversationMessage).where(ConversationMessage.session_id == session.id))
    db.delete(session)


def delete_repository(db: Session, repo: Repository) -> None:
    """Remove everything stored about a repository here. GitHub is not touched.

    Audit events stay, without their link, because an audit log that can be emptied
    is not one.
    """
    repository_id = repo.id
    db.execute(update(AuditLogEvent).where(AuditLogEvent.repository_id == repository_id).values(repository_id=None, issue_id=None, investigation_id=None, action_recommendation_id=None))
    investigations = db.query(Investigation.id).filter_by(repository_id=repository_id).scalar_subquery()
    db.execute(delete(models.AgentExecutionStep).where(models.AgentExecutionStep.investigation_id.in_(investigations)))
    runs = db.query(RHDAgentRun.id).filter_by(repository_id=repository_id).scalar_subquery()
    db.execute(delete(RHDAgentRunStep).where(RHDAgentRunStep.run_id.in_(runs)))
    tables = models.Repository.metadata.sorted_tables
    for table in reversed(tables):  # children before parents
        if "repository_id" in table.c and table.name != AuditLogEvent.__tablename__:
            db.execute(delete(table).where(table.c.repository_id == repository_id))
    db.execute(delete(Repository).where(Repository.id == repository_id))
    close_session(repository_id)
    remove_files(repository_id)
    db.expire_all()
