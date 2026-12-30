"""Repository health, the weekly brief and human-feedback agreement."""

from __future__ import annotations

import statistics
from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Comment, Commit, HumanFeedback, Investigation, Issue, PullRequest, Release, Repository
from app.services.issue_analysis import (  # noqa: F401 - re-exported for callers of the original module
    advanced_escalation,
    analyze_completeness,
    analyze_duplicates,
    analyze_priority,
    analyze_related_pull_requests,
    analyze_release_regression,
    analyze_security,
    as_utc,
    issue_text,
)
from app.services.triage import open_triage

HISTORY_WEEKS = 12
MIN_DIMENSIONS = 3
DIMENSION_INFO = {
    "backlog": "Share of synced issues that are closed",
    "staleness": "Share of open issues updated recently",
    "priority_risk": "How few open issues are high priority or critical",
    "duplicate_burden": "How few open issues look like duplicates",
    "response": "Median time until someone other than the author replies",
    "pr_flow": "Share of open pull requests updated recently",
    "hygiene": "How many of README, license, tests, CI, contributing guide and security policy exist",
}


def compute_telemetry(investigation: Investigation, retrieved_evidence_count: int, start_time: float | None = None, duration_ms: int | None = None) -> dict[str, object]:
    steps = list(investigation.steps) if investigation.id else []
    return {
        "duration_ms": duration_ms if duration_ms is not None else sum(step.duration_ms for step in steps),
        "agent_steps": len(steps),
        "retrieval_calls": sum(1 for step in steps if "search" in step.tool_name or "retriev" in step.tool_name),
        "github_calls": 0,
        "ai_provider_calls": 0,
        "retrieved_evidence_sources": retrieved_evidence_count,
        "error_count": sum(1 for step in steps if step.status not in {"SUCCESS", "INSUFFICIENT_EVIDENCE"}),
        "final_status": investigation.status,
        "token_usage": None,
    }


def _share(part: int, whole: int) -> int:
    return round(100 * part / whole) if whole else 0


# The Windows clock moves in steps, so something can carry the same time as "now". It still counts.
TICK = timedelta(microseconds=1)


def _within(value: datetime | None, start: datetime, end: datetime) -> bool:
    value = as_utc(value)
    return value is not None and start <= value < end


def first_response_hours(db: Session, repository_id: int, issues: list[Issue]) -> list[float]:
    """Hours until the first comment by somebody other than the issue's author.

    When only the newest comments were read, an older issue may have an earlier answer that is
    not here. So only issues opened after the oldest comment that was read are counted.
    """
    repo = db.get(Repository, repository_id)
    coverage = ((repo.sync_state or {}).get("coverage") or {}) if repo else {}
    comments: Any = coverage.get("comments") if isinstance(coverage, dict) else None
    oldest = as_utc(db.query(func.min(func.coalesce(Comment.updated_at, Comment.created_at))).filter(Comment.repository_id == repository_id).scalar()) if isinstance(comments, dict) and comments.get("limit_reached") else None
    by_id = {issue.id: issue for issue in issues if oldest is None or ((opened := as_utc(issue.created_at)) and opened >= oldest)}
    first: dict[int, datetime] = {}
    for issue_id, author, created in db.query(Comment.issue_id, Comment.author, Comment.created_at).filter(Comment.repository_id == repository_id):
        issue, moment = by_id.get(issue_id), as_utc(created)
        if not issue or not moment or not author or author == issue.author or author.endswith("[bot]"):
            continue
        if issue_id not in first or moment < first[issue_id]:
            first[issue_id] = moment
    hours = []
    for issue_id, moment in first.items():
        opened = as_utc(by_id[issue_id].created_at)
        if opened and moment >= opened:
            hours.append((moment - opened).total_seconds() / 3600)
    return hours


def weekly_history(db: Session, repository_id: int, issues: list[Issue], prs: list[PullRequest], now: datetime) -> list[dict[str, object]]:
    commits = [row for (row,) in db.query(Commit.committed_at).filter(Commit.repository_id == repository_id)]
    # Weeks end at midnight tonight, so repeated calls on one day agree.
    end = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    rows = []
    for offset in range(HISTORY_WEEKS - 1, -1, -1):
        stop = end - timedelta(weeks=offset)
        start = stop - timedelta(weeks=1)
        rows.append(
            {
                "week_start": start.date().isoformat(),
                "opened": sum(_within(item.created_at, start, stop) for item in issues),
                "closed": sum(_within(item.closed_at, start, stop) for item in issues),
                "merged": sum(_within(item.merged_at, start, stop) for item in prs),
                "commits": sum(_within(item, start, stop) for item in commits),
            }
        )
    return rows


def repository_health(db: Session, repository_id: int) -> dict[str, object]:
    now = datetime.now(UTC)
    repo = db.get(Repository, repository_id)
    issues = db.query(Issue).filter_by(repository_id=repository_id).all()
    prs = db.query(PullRequest).filter_by(repository_id=repository_id).all()
    releases = db.query(Release).filter_by(repository_id=repository_id).all()
    triage = open_triage(db, repository_id)
    open_issues = [item for item in issues if item.state == "OPEN"]
    open_prs = [item for item in prs if item.state == "OPEN"]
    stale_cutoff = now - timedelta(days=settings.stale_issue_days)

    def is_stale(item: Issue | PullRequest) -> bool:
        updated = as_utc(item.updated_at)
        return updated is not None and updated < stale_cutoff

    stale = [item for item in open_issues if is_stale(item)]
    stale_prs = [item for item in open_prs if is_stale(item)]
    levels = Counter(item.level for item in triage)
    decisions = Counter(item.decision for item in triage)
    duplicates = sum(1 for item in triage if item.duplicates["duplicate_state"] != "UNLIKELY_DUPLICATE")
    hours = first_response_hours(db, repository_id, issues)
    hygiene = (repo.profile or {}).get("hygiene") if repo else None

    dimensions: dict[str, int] = {}
    if len(issues) >= 5:
        dimensions["backlog"] = _share(len(issues) - len(open_issues), len(issues))
    if open_issues:
        dimensions["staleness"] = 100 - _share(len(stale), len(open_issues))
        dimensions["priority_risk"] = max(0, 100 - round(100 * (levels["HIGH"] + 2 * levels["CRITICAL"]) / len(open_issues)))
        dimensions["duplicate_burden"] = 100 - _share(duplicates, len(open_issues))
    if len(hours) >= 3:
        # 100 for a reply within a day, falling to 0 at two weeks.
        dimensions["response"] = max(0, min(100, round(100 - (statistics.median(hours) - 24) / (13 * 24) * 100)))
    if open_prs:
        dimensions["pr_flow"] = 100 - _share(len(stale_prs), len(open_prs))
    if isinstance(hygiene, dict):
        keys = ("readme", "license", "tests", "ci", "contributing", "security_policy")
        dimensions["hygiene"] = _share(sum(1 for key in keys if hygiene.get(key)), len(keys))

    enough = len(dimensions) >= MIN_DIMENSIONS and (len(issues) + len(prs) >= 3 or bool(hygiene))
    overall = round(sum(dimensions.values()) / len(dimensions)) if enough else None
    state = "INSUFFICIENT_DATA" if overall is None else "HEALTHY" if overall >= 80 else "WATCH" if overall >= 60 else "DEGRADED" if overall >= 40 else "CRITICAL_ATTENTION"
    week_ago = now - timedelta(days=7)
    new_7 = sum(_within(item.created_at, week_ago, now + TICK) for item in issues)
    closed_7 = sum(_within(item.closed_at, week_ago, now + TICK) for item in issues)
    weekly = weekly_history(db, repository_id, issues, prs, now)
    return {
        "overall_score": overall,
        "dimension_scores": dimensions,
        "dimension_info": {key: DIMENSION_INFO[key] for key in dimensions},
        "not_measured": [key for key in DIMENSION_INFO if key not in dimensions],
        "method": "Plain average of the dimensions that have data. The weights are a fixed convention, not a trained or validated model.",
        "signals": {
            "open_issue_count": len(open_issues),
            "total_issue_count": len(issues),
            "new_issues_last_7_days": new_7,
            "closed_issues_last_7_days": closed_7,
            "backlog_change": new_7 - closed_7,
            "stale_issue_count": len(stale),
            "stale_pr_count": len(stale_prs),
            "open_pr_count": len(open_prs),
            "high_priority_count": levels["HIGH"],
            "critical_count": levels["CRITICAL"],
            "possible_duplicate_count": duplicates,
            "needs_information_count": decisions["NEEDS_INFORMATION"],
            "maintainer_review_count": decisions["MAINTAINER_REVIEW"] + decisions["URGENT_REVIEW"],
            "security_signal_count": sum(1 for item in triage if item.security["security_state"] != "LOW_SECURITY_SIGNAL"),
            "average_first_response_hours": round(statistics.mean(hours), 2) if hours else None,
            "median_first_response_hours": round(statistics.median(hours), 2) if hours else None,
            "pr_activity": len(prs),
            "release_activity": len(releases),
        },
        "health_state": state,
        "distributions": {"classification": dict(Counter(item.category for item in triage)), "priority": dict(levels)},
        "history": {
            "issue_creation_vs_closure": [{"label": "last_7_days", "created": new_7, "closed": closed_7}],
            "weekly": weekly,
            "insufficient_history": sum(int(row["opened"]) + int(row["merged"]) + int(row["commits"]) for row in weekly) < 5,
            # Cut-off syncs under-count old weeks, so the reader must be told.
            "partial": bool(repo and any(isinstance(row, dict) and row.get("limit_reached") for row in ((repo.sync_state or {}).get("coverage") or {}).values())),
        },
    }


def _item(kind: str, row: Any, number: int | None, title: str, when: datetime | None, **extra: object) -> dict[str, object]:
    return {"source_type": kind, "source_id": row.id, "github_number": number, "title": title, "source_url": row.html_url, "at": as_utc(when), **extra}


def weekly_brief(db: Session, repository_id: int, now: datetime | None = None) -> dict[str, object]:
    """What changed in the last seven days, with a link for every item."""
    now = now or datetime.now(UTC)
    start = now - timedelta(days=7)
    health = repository_health(db, repository_id)
    issues = db.query(Issue).filter_by(repository_id=repository_id).order_by(Issue.updated_at.desc().nullslast()).all()
    prs = db.query(PullRequest).filter_by(repository_id=repository_id).order_by(PullRequest.updated_at.desc().nullslast()).all()
    releases = db.query(Release).filter_by(repository_id=repository_id).order_by(Release.published_at.desc().nullslast()).all()
    commits = db.query(Commit).filter_by(repository_id=repository_id).order_by(Commit.committed_at.desc().nullslast()).all()
    opened = [_item("ISSUE", row, row.github_issue_number, row.title, row.created_at) for row in issues if _within(row.created_at, start, now + TICK)]
    closed = [_item("ISSUE", row, row.github_issue_number, row.title, row.closed_at) for row in issues if _within(row.closed_at, start, now + TICK)]
    merged = [_item("PULL_REQUEST", row, row.github_pr_number, row.title, row.merged_at) for row in prs if _within(row.merged_at, start, now + TICK)]
    new_prs = [_item("PULL_REQUEST", row, row.github_pr_number, row.title, row.created_at) for row in prs if _within(row.created_at, start, now + TICK) and row.state == "OPEN"]
    published = [_item("RELEASE", row, None, row.name or row.tag, row.published_at) for row in releases if _within(row.published_at, start, now + TICK)]
    recent_commits = [_item("COMMIT", row, None, row.message.splitlines()[0][:160] if row.message else row.sha[:7], row.committed_at, sha=row.sha[:7]) for row in commits if _within(row.committed_at, start, now + TICK)]
    triage = sorted(open_triage(db, repository_id), key=lambda item: (-float(item.priority["priority_score"]), item.number))
    attention = [item.evidence() | {"priority": item.level, "decision": item.decision, "why": item.escalation["recommended_action"]} for item in triage if item.level in {"HIGH", "CRITICAL"} or item.decision in {"MAINTAINER_REVIEW", "URGENT_REVIEW"}][:8]
    counts = {"issues_opened": len(opened), "issues_closed": len(closed), "pull_requests_merged": len(merged), "pull_requests_opened": len(new_prs), "releases": len(published), "commits": len(recent_commits)}
    quiet = not any(counts.values())

    def plural(count: int, noun: str) -> str:
        return f"{count} {noun}{'' if count == 1 else 's'}"

    summary = (
        "No activity was recorded in the last seven days of synced data."
        if quiet
        else f"In the last seven days: {plural(len(opened), 'issue')} opened, {len(closed)} closed, {plural(len(merged), 'pull request')} merged, {plural(len(published), 'release')} published and {plural(len(recent_commits), 'commit')} made."
    )
    return {
        "period": {"start": start, "end": now, "days": 7},
        "summary": summary,
        "quiet": quiet,
        "counts": counts,
        "health": {"state": health["health_state"], "score": health["overall_score"]},
        "statistics": health["signals"],
        "issues_opened": opened[:15],
        "issues_closed": closed[:15],
        "pull_requests_merged": merged[:15],
        "pull_requests_opened": new_prs[:15],
        "releases": published[:5],
        "commits": recent_commits[:15],
        "needs_attention": attention,
        "generated_by": "deterministic rules",
    }


def evaluation_metrics(db: Session, repository_id: int) -> dict[str, object]:
    """Agreement between RepoGuardian and the people who reviewed its findings."""
    feedback = db.query(HumanFeedback).filter_by(repository_id=repository_id).all()
    labeled = [item for item in feedback if item.corrected_value or item.feedback_status in {"CORRECT", "INCORRECT", "ADJUSTED"}]
    if len(labeled) < 3:
        return {"status": "INSUFFICIENT_LABELED_DATA", "labeled_count": len(labeled), "metrics": {}, "confusion_matrix": []}
    metrics = {"human_agreement_rate": round(sum(item.feedback_status == "CORRECT" for item in labeled) / len(labeled), 4)}
    classified = [item for item in labeled if item.target_type == "classification"]
    if classified:
        metrics["classification_agreement"] = round(sum(item.feedback_status == "CORRECT" for item in classified) / len(classified), 4)
    matrix = Counter((item.original_value, item.corrected_value or item.original_value) for item in classified if item.feedback_status == "CORRECT" or item.corrected_value)
    return {
        "status": "OK",
        "labeled_count": len(labeled),
        "metrics": metrics,
        "confusion_matrix": [{"predicted": key[0], "actual": key[1], "count": value} for key, value in sorted(matrix.items())],
    }
