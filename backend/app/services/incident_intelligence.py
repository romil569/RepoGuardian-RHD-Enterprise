"""Lines up issues, pull requests, releases and commits around a described problem."""

from __future__ import annotations

from collections.abc import Sequence, Set
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.db.models import Commit, IncidentInvestigation, Issue, PullRequest, Release
from app.rag.agentic import retrieve_agentic_evidence
from app.services.issue_analysis import GENERIC, SYNONYMS, as_utc
from app.services.text import tokenize


def _concepts(*values: str | None) -> set[str]:
    return {SYNONYMS.get(token, token) for value in values for token in tokenize(value)}


def investigate_incident(db: Session, repository_id: int, query: str, persist: bool = True, reports: Sequence[int] = ()) -> dict[str, object]:
    evidence = retrieve_agentic_evidence(db, repository_id, query, top_k=6)
    named = db.query(Issue).filter(Issue.repository_id == repository_id, Issue.id.in_(list(reports))).all() if reports else []
    timeline = _timeline(db, repository_id, query, named)
    hypotheses = _hypotheses(timeline, {row.github_issue_number for row in named})
    result: dict[str, Any] = {
        "repository_id": repository_id,
        "query": query,
        "status": "COMPLETED" if evidence["evidence"] or timeline else "INSUFFICIENT_EVIDENCE",
        "timeline": timeline,
        "hypotheses": hypotheses,
        "evidence_refs": evidence["evidence"],
        "critic": evidence["critic"],
    }
    if persist:
        row = IncidentInvestigation(repository_id=repository_id, query=query, status=result["status"], hypotheses=hypotheses, timeline=timeline, evidence_refs=result["evidence_refs"])
        db.add(row)
        db.commit()
        result["investigation_id"] = row.id
    return result


def _timeline(db: Session, repository_id: int, query: str, named: Sequence[Issue] = ()) -> list[dict[str, object]]:
    """`named` are the reports the question is about. Their titles say what broke, which the question itself often does not."""
    wanted = {term for term in _concepts(query, *(row.title for row in named)) if term not in GENERIC}
    rows: list[dict[str, object]] = []

    def consider(kind: str, when: datetime | None, title: str, url: str | None, texts: tuple[str | None, ...], **extra: object) -> None:
        shared = sorted(wanted & _concepts(title, *texts))
        if when and shared:
            rows.append({"type": kind, "timestamp": as_utc(when).isoformat(), "title": title, "url": url, "matched_terms": shared[:6], **extra})

    def recent(model: Any, column: Any, limit: int) -> Any:
        return db.query(model).filter_by(repository_id=repository_id).order_by(column.desc().nullslast()).limit(limit)

    for item in recent(Release, Release.published_at, 20):
        consider("release", item.published_at, item.name or item.tag, item.html_url, (item.tag, item.body), tag=item.tag)
    for item in recent(PullRequest, PullRequest.updated_at, 200):
        consider("pull_request", item.merged_at or item.created_at or item.updated_at, item.title, item.html_url, (item.body,), number=item.github_pr_number, merged=item.merged_at is not None)
    for item in recent(Issue, Issue.created_at, 300):
        consider("issue", item.created_at or item.updated_at, item.title, item.html_url, (item.body, " ".join(item.labels or [])), number=item.github_issue_number)
    for item in recent(Commit, Commit.committed_at, 200):
        consider("commit", item.committed_at, (item.message or item.sha).splitlines()[0][:160], item.html_url, (), sha=item.sha[:7])
    rows.sort(key=lambda row: len(row["matched_terms"]), reverse=True)
    return sorted(rows[:15], key=lambda row: str(row["timestamp"]))


def _hypotheses(timeline: list[dict[str, object]], named: Set[int] = frozenset()) -> list[dict[str, object]]:
    """Changes that landed in the three weeks before the first matching report."""
    reports = [row for row in timeline if row["type"] == "issue"]
    reports = [row for row in reports if row.get("number") in named] or reports
    if not reports:
        if not timeline:
            return [{"hypothesis": "INSUFFICIENT_EVIDENCE", "confidence": "LOW", "evidence_count": 0}]
        return [{"hypothesis": "These changes share wording with the question, but no matching issue was found. This is correlation, not proof of causation.", "confidence": "LOW", "evidence_count": len(timeline), "evidence": timeline[-5:]}]
    first = datetime.fromisoformat(str(reports[0]["timestamp"])).astimezone(UTC)
    changes = [row for row in timeline if row["type"] != "issue" and (row["type"] != "pull_request" or row.get("merged")) and timedelta(0) <= first - datetime.fromisoformat(str(row["timestamp"])).astimezone(UTC) <= timedelta(days=21)]
    if not changes:
        return [{"hypothesis": "No related change was found in the three weeks before the first report, so there is no correlation to follow up in the synced data.", "confidence": "LOW", "evidence_count": len(reports), "evidence": reports[:3]}]
    changes.sort(key=lambda row: (len(row["matched_terms"]), str(row["timestamp"])), reverse=True)
    return [
        {
            "hypothesis": f"{str(row['type']).replace('_', ' ').capitalize()} \"{row['title']}\" landed shortly before the first report. This is correlation, not proof of causation.",
            "confidence": "MEDIUM" if len(row["matched_terms"]) >= 2 else "LOW",
            "evidence_count": 1 + len(reports),
            "evidence": [row, *reports[:3]],
            "how_to_check": "Revert or disable this change in a test environment and see whether the problem disappears.",
        }
        for row in changes[:3]
    ]
