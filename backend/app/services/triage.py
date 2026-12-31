"""Repository-wide triage: the single-issue rules applied to every synchronized issue.

Reviews, health, priorities and answers all read this one result, so they agree with
each other and nothing depends on somebody having opened each issue first.
"""

from __future__ import annotations

import heapq
from collections import defaultdict
from dataclasses import dataclass
from weakref import WeakKeyDictionary

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.agents.tools.analysis import classify_issue
from app.core.config import settings
from app.db.models import Comment, Investigation, Issue, Release
from app.services.issue_analysis import (
    SAME_PROBLEM,
    advanced_escalation,
    analyze_completeness,
    analyze_priority,
    analyze_security,
    common_terms,
    comparable,
    concept_vector,
    duplicate_result,
    explain_duplicate,
    release_regression,
    similarity,
    without_common,
)

MAX_CACHED = 16
# A group is a stronger claim than "look at this one too" on a single issue, so the link that joins it needs a higher score.
MIN_GROUP_SCORE = SAME_PROBLEM
NEAR_MISS = 0.05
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
    common = common_terms(vectors.values())
    vectors = {key: without_common(vector, common) for key, vector in vectors.items()}
    classes = {issue.id: classify_issue(issue) for issue in issues}
    ready = {issue.id: comparable(issue, vectors[issue.id], str(classes[issue.id]["category"]), common) for issue in issues}
    # Only issues sharing a distinctive term can be duplicates, which avoids comparing every pair.
    postings: dict[str, list[int]] = defaultdict(list)
    for issue in issues:
        for term in ready[issue.id].terms:
            postings[term].append(issue.id)
    result: dict[int, IssueTriage] = {}
    # A comparison gives the same score in both directions, so each pair is compared once.
    scores: dict[int, list[tuple[float, int, int, tuple[float, float, float]]]] = defaultdict(list)
    for issue in issues:
        left = ready[issue.id]
        for other in {other for term in left.terms for other in postings[term] if other > issue.id}:
            right = ready[other]
            found = similarity(left, right, common)
            rank = -round(found[0], 4)
            scores[issue.id].append((rank, right.issue.github_issue_number, other, found))
            scores[other].append((rank, issue.github_issue_number, issue.id, found))
    for issue in issues:
        category = str(classes[issue.id]["category"])
        best = heapq.nsmallest(5, scores[issue.id])
        duplicates = duplicate_result([explain_duplicate(ready[issue.id], ready[other], found, common) for _, _, other, found in best], limit=5)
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
    """Group issues that all look alike, with at least one open. Each issue appears in one group."""
    triage = triage_repository(db, repository_id)
    pairs: dict[frozenset[int], float] = {}
    for item in triage.values():
        for candidate in item.duplicates["duplicate_candidates"]:
            other, score = int(candidate["candidate_issue_id"]), float(candidate["final_duplicate_score"])
            if score >= settings.duplicate_possible_threshold - NEAR_MISS and (item.is_open or triage[other].is_open):
                pairs[frozenset((item.issue_id, other))] = score
    # Every member has to resemble every other one. Joining on a single link would chain unrelated reports together.
    member_of: dict[int, list[int]] = {}
    for pair, score in sorted(pairs.items(), key=lambda entry: (-entry[1], sorted(entry[0]))):
        if score < MIN_GROUP_SCORE:
            break
        # A very strong link may bring in an issue that just misses the limit with another member.
        needed = settings.duplicate_possible_threshold - (NEAR_MISS if score >= settings.duplicate_very_likely_threshold else 0)
        left, right = (member_of.setdefault(issue_id, [issue_id]) for issue_id in sorted(pair))
        if left is right or any(pairs.get(frozenset((one, two)), 0.0) < needed for one in left for two in right):
            continue
        left.extend(right)
        member_of.update(dict.fromkeys(right, left))
    scores: dict[int, float] = defaultdict(float)
    groups: dict[int, list[IssueTriage]] = {id(group): [triage[issue_id] for issue_id in group] for group in member_of.values()}
    for pair, score in pairs.items():
        left, right = pair
        if left in member_of and member_of[left] is member_of.get(right):
            scores[left], scores[right] = max(scores[left], score), max(scores[right], score)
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
