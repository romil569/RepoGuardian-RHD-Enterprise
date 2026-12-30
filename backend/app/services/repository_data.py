"""Recent activity, the exportable report, and removal of one repository's local data."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from app.db import models
from app.db.models import AuditLogEvent, Commit, ConversationMessage, Investigation, Issue, PublicSession, PullRequest, Release, Repository, RHDAgentRun, RHDAgentRunStep
from app.services.assessments import maintenance_review, release_readiness
from app.services.hdr_handoff import remove_files
from app.services.issue_analysis import as_utc
from app.services.rhd import full_repository_review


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


def _escape(text: object) -> str:
    """Repository text is quoted into the report, so its Markdown must not take effect."""
    value = " ".join(str(text).split())
    for character in "\\`*_[]<>|#!":
        value = value.replace(character, f"\\{character}")
    return value


def _link(item: dict[str, Any]) -> str:
    number = item.get("github_number")
    label = f"#{number} {item.get('title')}" if number else str(item.get("title"))
    url = item.get("source_url") or item.get("url")
    return f"[{_escape(label)}]({url})" if str(url or "").startswith("https://") else _escape(label)


def markdown_report(db: Session, repository_id: int, now: datetime) -> str:
    review = full_repository_review(db, repository_id)
    readiness = release_readiness(db, repository_id)
    maintenance = maintenance_review(db, repository_id)
    repo, health = review["repository"], review["health"]
    score = f"{health['overall_score']}/100" if health["overall_score"] is not None else "not scored"
    lines = [
        f"# RepoGuardian report: {repo['full_name']}",
        "",
        f"Created {now:%Y-%m-%d %H:%M} UTC from data synced {repo['last_synced_at'] or 'never'}. Written by fixed rules, not a language model. Check the linked sources before acting.",
        "",
        "## Health",
        "",
        f"{str(health['health_state']).replace('_', ' ').capitalize()} ({score})",
        "",
        *[f"- {key.replace('_', ' ').capitalize()}: {value}/100. {health['dimension_info'][key]}." for key, value in health["dimension_scores"].items()],
        "",
        "## What to do first",
        "",
        *([f"{index}. {_link(item['evidence'][0])}: {item['priority'].lower()} priority, {_escape(item['reason'])}. {item['recommended_human_action']}" for index, item in enumerate(review["recommended_action_plan"], start=1)] or ["Nothing urgent was found."]),
        "",
        "## Release checklist",
        "",
        f"{readiness['state'].replace('_', ' ').capitalize()}. {readiness['summary']}",
        "",
        "| Check | Result | Detail |",
        "| --- | --- | --- |",
        *[f"| {check['name']} | {str(check['status']).lower()} | {_escape(check['summary'])} |" for check in readiness["checks"]],
        "",
        "## Maintenance",
        "",
        *([f"- **{_escape(item['title'])}** ({item['severity'].lower()}). {_escape(item['detail'])} {item['recommended_action']}" for item in maintenance["findings"]] or ["No findings."]),
        "",
        "## Limits of this report",
        "",
        *[f"- {item}" for item in dict.fromkeys([*readiness["limitations"], *maintenance["limitations"]])],
        "",
    ]
    return "\n".join(lines)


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
    remove_files(repository_id)
    db.expire_all()
