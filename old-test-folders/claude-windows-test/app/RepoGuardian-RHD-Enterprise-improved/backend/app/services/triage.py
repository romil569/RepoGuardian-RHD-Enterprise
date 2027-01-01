"""Repository-wide triage: the single-issue rules applied to every synchronized issue.

Reviews, health, priorities and answers all read this one result, so they agree with
each other and nothing depends on somebody having opened each issue first.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from weakref import WeakKeyDictionary

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.agents.tools.analysis import classify_issue
from app.core.config import settings
from app.db.models import Comment, Investigation, Issue, Release
from app.services.issue_analysis import (
    advanced_escalation,
    analyze_completeness,
    analyze_priority,
    analyze_security,
    concept_vector,
    distinctive_terms,
    duplicate_result,
    release_regression,
    score_duplicate,
)

MAX_CACHED = 16
_cache: WeakKeyDictionary = WeakKeyDictionary()


@dataclass(frozen=True)
class IssueTriage:
    issue_id: int
    number: int
    title: str
    url: str
    state: str
    category: str
    classification: dict[str, object]
    completeness: dict[str, object]
    duplicates: dict[str, object]
    security: dict[str, object]
    release: dict[str, object]
    priority: dict[str, object]
    escalation: dict[str, object]
    comment_count: int

    @property
    def is_open(self) -> bool:
        return self.state == "OPEN"

    @property
    def level(self) -> str:
        return str(self.priority["priority"])

    @property
    def decision(self) -> str:
        return str(self.escalation["decision"])

    def evidence(self) -> dict[str, object]:
        return {"source_type": "ISSUE", "source_id": self.issue_id, "github_number": self.number, "title": self.title, "source_url": self.url}


def _version(db: Session, repository_id: int) -> tuple[object, ...]:
    issues = db.query(func.count(Issue.id), func.max(Issue.id), func.max(Issue.updated_at), func.max(Issue.last_synced_at)).filter(Issue.repository_id == repository_id).one()
    releases = db.query(func.count(Release.id), func.max(Release.id)).filter(Release.repository_id == repository_id).one()
    comments = db.query(func.count(Comment.id)).filter(Comment.repository_id == repository_id).scalar()
    return (*issues, *releases, comments, settings.duplicate_possible_threshold, settings.security_escalation_threshold)


def triage_repository(db: Session, repository_id: int) -> dict[int, IssueTriage]:
    """Triage for every synced issue, keyed by issue id. Cached until the synced data changes."""
    bucket = _cache.setdefault(db.get_bind(), {})
    version = _version(db, repository_id)
    cached = bucket.get(repository_id)
    if cached and cached[0] == version:
        return cached[1]
    result = _compute(db, repository_id)
    if len(bucket) >= MAX_CACHED:
        bucket.pop(next(iter(bucket)))
    bucket[repository_id] = (version, result)
    return result


def _compute(db: Session, repository_id: int) -> dict[int, IssueTriage]:
    issues = db.query(Issue).filter_by(repository_id=repository_id).order_by(Issue.github_issue_number).all()
    releases = db.query(Release).filter_by(repository_id=repository_id).order_by(Release.published_at.desc().nullslast()).limit(30).all()
    comments = dict(db.query(Comment.issue_id, func.count(Comment.id)).filter(Comment.repository_id == repository_id).group_by(Comment.issue_id).all())
    vectors = {issue.id: concept_vector(issue) for issue in issues}
    classes = {issue.id: classify_issue(issue) for issue in issues}
    by_id = {issue.id: issue for issue in issues}
    # Only issues sharing a distinctive term can be duplicates, which avoids comparing every pair.
    postings: dict[str, list[int]] = defaultdict(list)
    for issue in issues:
        for term in distinctive_terms(vectors[issue.id]):
            postings[term].append(issue.id)
    result: dict[int, IssueTriage] = {}
    for issue in issues:
        neighbours = {other for term in distinctive_terms(vectors[issue.id]) for other in postings[term]} - {issue.id}
        category = str(classes[issue.id]["category"])
        duplicates = duplicate_result(
            [score_duplicate(issue, by_id[other], vectors[issue.id], vectors[other], category, str(classes[other]["category"])) for other in neighbours], limit=5
        )
        completeness = analyze_completeness(issue, category)
        security = analyze_security(issue)
        release = release_regression(issue, releases)
        priority = analyze_priority(issue, category, duplicates, completeness, security, release, int(comments.get(issue.id, 0)))
        result[issue.id] = IssueTriage(
            issue.id, issue.github_issue_number, issue.title, issue.html_url, issue.state, category, classes[issue.id], completeness, duplicates, security, release, priority,
            advanced_escalation(duplicates, completeness, security, release, priority), int(comments.get(issue.id, 0)),
        )
    return result


def open_triage(db: Session, repository_id: int) -> list[IssueTriage]:
    return [item for item in triage_repository(db, repository_id).values() if item.is_open]


def latest_investigations(db: Session, repository_id: int) -> dict[int, Investigation]:
    latest: dict[int, Investigation] = {}
    for item in db.query(Investigation).filter_by(repository_id=repository_id).order_by(Investigation.created_at, Investigation.id):
        latest[item.issue_id] = item
    return latest


def duplicate_clusters(db: Session, repository_id: int, limit: int = 8) -> list[dict[str, object]]:
    """Group open issues that point at each other. Each issue appears in one group."""
    triage = triage_repository(db, repository_id)
    parent = {issue_id: issue_id for issue_id in triage}

    def find(item: int) -> int:
        while parent[item] != item:
            parent[item] = parent[parent[item]]
            item = parent[item]
        return item

    scores: dict[int, float] = defaultdict(float)
    for item in triage.values():
        if not item.is_open:
            continue
        for candidate in item.duplicates["duplicate_candidates"]:
            score = float(candidate["final_duplicate_score"])
            other = int(candidate["candidate_issue_id"])
            # A chain of weak matches would merge unrelated reports, so joining needs a stronger score than flagging.
            if score >= settings.duplicate_possible_threshold and (find(item.issue_id) == item.issue_id and find(other) == other or score >= settings.duplicate_very_likely_threshold):
                scores[item.issue_id] = max(scores[item.issue_id], score)
                scores[other] = max(scores[other], score)
                parent[find(other)] = find(item.issue_id)
    groups: dict[int, list[IssueTriage]] = defaultdict(list)
    for issue_id in scores:
        groups[find(issue_id)].append(triage[issue_id])
    clusters = []
    for members in groups.values():
        if len(members) < 2:
            continue
        members.sort(key=lambda item: item.number)
        top = max(scores[item.issue_id] for item in members)
        clusters.append(
            {
                "name": f"Similar to #{members[0].number}: {members[0].title}"[:120],
                "similarity": "HIGH" if top >= settings.duplicate_very_likely_threshold else "MEDIUM",
                "top_score": round(top, 4),
                "members": [{"number": item.number, "title": item.title, "url": item.url, "state": item.state, "score": round(scores[item.issue_id], 4)} | item.evidence() for item in members],
                "recommended": "Compare these reports and keep one open. RepoGuardian never closes issues by itself.",
            }
        )
    return sorted(clusters, key=lambda item: -float(item["top_score"]))[:limit]
