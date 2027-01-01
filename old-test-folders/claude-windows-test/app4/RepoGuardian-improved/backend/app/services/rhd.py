"""Repository review: one picture of a repository, computed from its synced data."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import ActionRecommendation, IndexedDocument, Issue, PullRequest, Release, Repository
from app.github.client import GitHubServiceError
from app.services.advanced_intelligence import repository_health
from app.services.assessments import file_ref
from app.services.github_sync import connect_repository, sync_repository
from app.services.intents import RHD_INTENTS, route_intent  # noqa: F401 - part of this module's public interface
from app.services.pr_intelligence import open_pr_risks
from app.services.source_analysis import analyze_repository_source
from app.services.triage import IssueTriage, duplicate_clusters, latest_investigations, open_triage  # noqa: F401

NAME = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})"
REPO_URL = re.compile(rf"^(?:https?://)?(?:www\.)?github\.com/({NAME})/([A-Za-z0-9_.-]{{1,100}}?)(?:\.git)?(?:/(?:tree|blob|issues|pulls?|releases|commits?|actions|wiki)(?:/.*)?)?/?(?:[?#].*)?$", re.I)
REPO_SSH = re.compile(rf"^git@github\.com:({NAME})/([A-Za-z0-9_.-]{{1,100}}?)(?:\.git)?$", re.I)
REPO_SHORT = re.compile(rf"^({NAME})/([A-Za-z0-9_.-]{{1,100}}?)(?:\.git)?$")


@dataclass(frozen=True)
class ParsedRepository:
    full_name: str
    html_url: str


def parse_repository_input(value: str) -> ParsedRepository:
    text = value.strip()
    match = next((found for pattern in (REPO_URL, REPO_SSH, REPO_SHORT) if (found := pattern.match(text))), None)
    if not match or match.group(2) in {".", ".."}:
        raise ValueError("Enter a GitHub repository as owner/repository or as a github.com link")
    full_name = f"{match.group(1)}/{match.group(2)}"
    return ParsedRepository(full_name=full_name, html_url=f"https://github.com/{full_name}")


def repository_access_mode(repo: Repository) -> str:
    writable = settings.github_write_mode == "enabled" and repo.full_name.lower() == settings.allowed_write_repository.lower()
    if writable and (not settings.public_analysis_mode or settings.enable_public_write_actions):
        return "WRITE_WITH_APPROVAL"
    return "READ_ONLY_PRIVATE" if repo.is_private else "READ_ONLY_PUBLIC"


def onboard_repository(db: Session, repository_input: str, run_sync: bool = True) -> dict[str, Any]:
    parsed = parse_repository_input(repository_input)
    repo, created = connect_repository(db, parsed.full_name)
    sync_result: dict[str, Any] | None = None
    if run_sync:
        sync_result = sync_repository(db, repo.id)
        try:
            sync_result["source_analysis"] = analyze_repository_source(db, repo.id)
        except GitHubServiceError as exc:
            # History without source is still useful, so report the gap instead of failing.
            db.rollback()
            sync_result["source_analysis"] = {"error": str(exc)}
    return {
        "status": "connected",
        "created": created,
        "repository": repo_summary(db, repo),
        "access_mode": repository_access_mode(repo),
        "sync_result": sync_result,
        "rhd_status": "INDEXING_COMPLETE" if run_sync else "READY",
        "initial_scan": initial_scan(db, repo.id),
        "review": full_repository_review(db, repo.id),
    }


def repo_summary(db: Session, repo: Repository) -> dict[str, Any]:
    def count(model: Any, **where: object) -> int:
        return db.query(func.count(model.id)).filter_by(repository_id=repo.id, **where).scalar() or 0

    state = repo.sync_state or {}
    profile = repo.profile or {}
    return {
        "id": repo.id,
        "full_name": repo.full_name,
        "owner": repo.owner,
        "name": repo.name,
        "html_url": repo.html_url,
        "description": repo.description,
        "default_branch": repo.default_branch,
        "language": repo.language,
        "stars": repo.stars,
        "is_private": repo.is_private,
        "is_archived": repo.is_archived,
        "pushed_at": repo.pushed_at,
        "last_synced_at": repo.last_synced_at,
        "access_mode": repository_access_mode(repo),
        "indexed_documents": count(IndexedDocument),
        "open_issues": count(Issue, state="OPEN"),
        "open_pull_requests": count(PullRequest, state="OPEN"),
        "source_analyzed": bool(profile),
        "files_read": profile.get("files_read", 0),
        "license": state.get("license"),
        "topics": state.get("topics") or [],
        "coverage": state.get("coverage") or {},
    }


def repository_snapshot(db: Session, repository_id: int) -> dict[str, Any]:
    repo = db.get(Repository, repository_id)
    if not repo:
        raise ValueError("Repository not found")
    return {
        "repository": repo,
        "issues": db.query(Issue).filter_by(repository_id=repository_id).order_by(Issue.github_issue_number).all(),
        "pull_requests": db.query(PullRequest).filter_by(repository_id=repository_id).order_by(PullRequest.github_pr_number).all(),
        "releases": db.query(Release).filter_by(repository_id=repository_id).order_by(Release.published_at.desc().nullslast()).all(),
        "pending": db.query(ActionRecommendation).filter(ActionRecommendation.repository_id == repository_id, ActionRecommendation.status == "PENDING", ActionRecommendation.action_type != "NO_ACTION").all(),
        "triage": open_triage(db, repository_id),
        "health": repository_health(db, repository_id),
        "indexed_documents": db.query(IndexedDocument).filter_by(repository_id=repository_id).count(),
    }


def initial_scan(db: Session, repository_id: int) -> dict[str, Any]:
    snap = repository_snapshot(db, repository_id)
    repo, triage, health = snap["repository"], snap["triage"], snap["health"]
    synced = repo.last_synced_at is not None or bool(snap["issues"] or snap["pull_requests"])
    profile = repo.profile or {}
    state = "COMPLETED" if synced else "NOT_RUN"
    duplicates = sum(1 for item in triage if item.duplicates["duplicate_state"] != "UNLIKELY_DUPLICATE")
    security = sum(1 for item in triage if item.security["security_state"] != "LOW_SECURITY_SIGNAL")
    score = f"{health['overall_score']}/100" if health["overall_score"] is not None else "not enough data for a score"
    steps = [
        ("Repository metadata", "COMPLETED", repo.full_name),
        ("Issues", state, f"{len(snap['issues'])} synced, {len(triage)} open"),
        ("Pull requests", state, f"{len(snap['pull_requests'])} synced"),
        ("Releases", state, f"{len(snap['releases'])} synced"),
        ("Source files", "COMPLETED" if profile else "NOT_RUN", f"{profile.get('files_read', 0)} files read"),
        ("Duplicate check", state, f"{duplicates} open issues look like duplicates"),
        ("Security wording", state, f"{security} open issues mention security"),
        ("Priorities", state, ", ".join(f"{count} {level.lower()}" for level, count in Counter(item.level for item in triage).items()) or "no open issues"),
        ("Health", state, f"{str(health['health_state']).replace('_', ' ').lower()}, {score}"),
        ("Search index", "COMPLETED" if snap["indexed_documents"] else "NOT_RUN", f"{snap['indexed_documents']} documents"),
    ]
    return {"status": "COMPLETED" if synced else "NOT_SYNCED", "steps": [{"name": name, "status": status, "summary": summary} for name, status, summary in steps]}


def _assessment(snap: dict[str, Any]) -> dict[str, Any]:
    signals = snap["health"]["signals"]

    def line(key: str, one: str, many: str) -> str | None:
        count = signals.get(key) or 0
        return f"1 {one}" if count == 1 else f"{count} {many}" if count else None

    risks = [
        item
        for item in (
            line("critical_count", "open issue is rated critical", "open issues are rated critical"),
            line("security_signal_count", "open issue mentions security", "open issues mention security"),
            line("high_priority_count", "open issue is rated high priority", "open issues are rated high priority"),
            line("possible_duplicate_count", "open issue looks like a duplicate", "open issues look like duplicates"),
            line("needs_information_count", "open issue is missing key details", "open issues are missing key details"),
            line("stale_pr_count", "open pull request has gone quiet", "open pull requests have gone quiet"),
        )
        if item
    ]
    if snap["pending"]:
        focus = f"Decide on the {len(snap['pending'])} suggested action{'s' if len(snap['pending']) != 1 else ''} in the review queue."
    elif risks:
        focus = "Start with the first item in the priorities list."
    elif snap["issues"] or snap["pull_requests"]:
        focus = "Nothing urgent stands out in the synced data."
    else:
        focus = "Sync the repository to get an assessment."
    return {
        "state": snap["health"]["health_state"],
        "health_score": snap["health"]["overall_score"],
        "main_signals": risks or ["No risk signals were found in the synced data."],
        "top_risks": risks[:5],
        "recommended_maintainer_focus": focus,
    }


def executive_assessment(db: Session, repository_id: int) -> dict[str, Any]:
    return _assessment(repository_snapshot(db, repository_id))


REASONS = {
    "SECURITY_RISK": "strong security wording",
    "POSSIBLE_SECURITY_RISK": "possible security wording",
    "REPOSITORY_HIGH_PRIORITY_LABEL": "labelled high priority",
    "POSSIBLE_RELEASE_REGRESSION": "possible release regression",
    "MULTIPLE_RELATED_REPORTS": "similar reports exist",
    "ACTIVE_DISCUSSION": "active discussion",
    "USER_IMPACT": "affects users",
    "INCOMPLETE_REPORT": "missing details",
}


def _issue_action(item: IssueTriage, pending: ActionRecommendation | None) -> dict[str, Any] | None:
    score = float(item.priority["priority_score"])
    if item.level == "LOW" and item.decision == "NORMAL_QUEUE" and not pending:
        return None
    reasons = [REASONS[name] for name in item.priority["signals"] if name in REASONS]
    if pending:
        reasons.append("a suggested action is waiting")
    return {
        "priority": item.level,
        "rank": round(100 * score + (10 if pending else 0), 1),
        "reason": ", ".join(reasons) or "open issue",
        "evidence": [item.evidence() | {"type": "Issue", "label": f"#{item.number}", "url": item.url}],
        "affected": {"type": "issue", "number": item.number, "id": item.issue_id, "title": item.title, "url": item.url},
        "recommended_human_action": f"Decide on the suggested action for #{item.number} in the review queue." if pending else str(item.escalation["recommended_action"]),
    }


def _top_actions(db: Session, snap: dict[str, Any], limit: int) -> list[dict[str, Any]]:
    pending = {item.issue_id: item for item in snap["pending"]}
    actions = [action for item in snap["triage"] if (action := _issue_action(item, pending.get(item.issue_id)))]
    for risk in open_pr_risks(db, snap["repository"].id):
        if risk["risk_level"] == "LOW":
            continue
        actions.append(
            {
                "priority": risk["risk_level"],
                "rank": round(70 * float(risk["risk_score"]), 1),
                "reason": "; ".join(str(item["reason"]) for item in risk["factors"][:3]),
                "evidence": [risk["evidence_refs"][0] | {"source_type": "PULL_REQUEST", "type": "Pull request", "label": f"#{risk['github_pr_number']}"}],
                "affected": {"type": "pull_request", "number": risk["github_pr_number"], "id": risk["pull_request_id"], "title": risk["title"], "url": risk["url"]},
                "recommended_human_action": "Review this pull request with the listed risks in mind.",
            }
        )
    return sorted(actions, key=lambda item: (-item["rank"], item["affected"]["number"]))[:limit]


def top_actions(db: Session, repository_id: int, limit: int = 5) -> list[dict[str, Any]]:
    return _top_actions(db, repository_snapshot(db, repository_id), limit)


def _issue_clusters(snap: dict[str, Any]) -> list[dict[str, Any]]:
    groups: dict[str, list[IssueTriage]] = defaultdict(list)
    for item in snap["triage"]:
        groups[item.category].append(item)
    clusters = []
    for name, items in sorted(groups.items(), key=lambda group: -len(group[1])):
        levels = Counter(item.level for item in items)
        duplicates = sum(1 for item in items if item.duplicates["duplicate_state"] != "UNLIKELY_DUPLICATE")
        clusters.append(
            {
                "name": name.replace("_", " ").capitalize(),
                "category": name,
                "issue_count": len(items),
                "risk": "HIGH" if levels["CRITICAL"] or levels["HIGH"] >= 2 else "MEDIUM" if levels["HIGH"] or duplicates else "LOW",
                "priority_distribution": dict(levels),
                "duplicate_concentration": duplicates,
                "representative_issues": [{"number": item.number, "title": item.title, "url": item.url} for item in items[:4]],
            }
        )
    return clusters


def issue_clusters(db: Session, repository_id: int) -> list[dict[str, Any]]:
    return _issue_clusters(repository_snapshot(db, repository_id))


def _workload(snap: dict[str, Any]) -> dict[str, Any]:
    signals = {
        "pending_human_actions": len(snap["pending"]),
        "high_priority_issues": sum(1 for item in snap["triage"] if item.level in {"HIGH", "CRITICAL"}),
        "security_review_queue": sum(1 for item in snap["triage"] if item.security["security_state"] != "LOW_SECURITY_SIGNAL"),
        "needs_information_issues": sum(1 for item in snap["triage"] if item.decision == "NEEDS_INFORMATION"),
        "open_pull_requests": sum(1 for item in snap["pull_requests"] if item.state == "OPEN"),
    }
    score = signals["pending_human_actions"] * 2 + signals["high_priority_issues"] * 3 + signals["security_review_queue"] * 3 + signals["needs_information_issues"] + signals["open_pull_requests"]
    return {
        "load": "OVERLOADED" if score >= 30 else "HIGH" if score >= 18 else "MODERATE" if score >= 8 else "LOW",
        "score": score,
        "rules": "pending*2 + high_priority*3 + security*3 + needs_information + open_prs",
        "signals": signals,
    }


def maintainer_workload(db: Session, repository_id: int) -> dict[str, Any]:
    return _workload(repository_snapshot(db, repository_id))


def full_repository_review(db: Session, repository_id: int) -> dict[str, Any]:
    snap = repository_snapshot(db, repository_id)
    repo, triage = snap["repository"], snap["triage"]
    assessment = _assessment(snap)
    actions = _top_actions(db, snap, 12)
    clusters = duplicate_clusters(db, repository_id)
    profile = repo.profile or {}

    def row(item: IssueTriage, **extra: object) -> dict[str, object]:
        return item.evidence() | {"id": item.issue_id, "number": item.number, "url": item.url, **extra}

    return {
        "repository": repo_summary(db, repo),
        "generated_at": datetime.now(UTC).isoformat(),
        "executive_assessment": assessment,
        "health": snap["health"],
        "issue_backlog": {"total": len(snap["issues"]), "open": len(triage), "clusters": _issue_clusters(snap)},
        "pr_activity": {"total": len(snap["pull_requests"]), "open": sum(1 for item in snap["pull_requests"] if item.state == "OPEN"), "merged": sum(1 for item in snap["pull_requests"] if item.merged_at)},
        "release_stability": {
            "releases": len(snap["releases"]),
            "latest": {"tag": snap["releases"][0].tag, "url": snap["releases"][0].html_url, "published_at": snap["releases"][0].published_at} if snap["releases"] else None,
            "release_related_issues": [row(item, state=item.release["regression_state"], releases=item.release["matching_releases"]) for item in triage if item.release["regression_state"] != "NO_RELEASE_CORRELATION"][:8],
        },
        "duplicate_burden": {"clusters": clusters, "count": len(clusters)},
        "incomplete_reports": [row(item, score=item.completeness["score"], missing=item.completeness["missing_information"]) for item in triage if item.decision == "NEEDS_INFORMATION"][:8],
        "security_signals": [row(item, signal=item.security) for item in triage if item.security["security_state"] != "LOW_SECURITY_SIGNAL"][:8],
        "high_priority_issues": [row(item, priority=item.level) for item in triage if item.level in {"HIGH", "CRITICAL"}][:12],
        "maintainer_workload": _workload(snap),
        "top_risks": assessment["top_risks"],
        "recommended_action_plan": actions[:5],
        "source": {
            "analyzed": bool(profile),
            "languages": profile.get("languages") or [],
            "technologies": profile.get("technologies") or [],
            "hygiene": profile.get("hygiene") or {},
            "files_read": profile.get("files_read", 0),
            "limited": bool(profile.get("limited")),
        },
        "evidence": _review_evidence(repo, actions, snap),
        "automation_level": {"analyze": "AUTOMATIC", "recommend": "AUTOMATIC", "external_action": "HUMAN_APPROVAL_REQUIRED"},
        "confidence": confidence_for_review(snap),
    }


def _review_evidence(repo: Repository, actions: list[dict[str, Any]], snap: dict[str, Any]) -> list[dict[str, Any]]:
    rows = [evidence for action in actions for evidence in action["evidence"]]
    rows += [{"source_type": "RELEASE", "source_id": item.id, "github_number": None, "title": item.name or item.tag, "source_url": item.html_url} for item in snap["releases"][:1]]
    if readme := ((repo.profile or {}).get("hygiene") or {}).get("readme"):
        rows.append(file_ref(repo, readme))
    return rows[:12]


def confidence_for_review(snap: dict[str, Any]) -> str:
    """How complete the underlying data is. It says nothing about any single finding."""
    repo = snap["repository"]
    coverage = ((repo.sync_state or {}).get("coverage") or {}).values()
    capped = any(isinstance(item, dict) and item.get("open_limit_reached", item.get("limit_reached")) for item in coverage)
    if not snap["indexed_documents"] or snap["health"]["overall_score"] is None:
        return "Low"
    return "High" if repo.profile and not capped and snap["indexed_documents"] >= 10 else "Medium"


def answer_question(db: Session, repository_id: int, question: str, session_context: dict[str, Any] | None = None) -> dict[str, Any]:
    from app.services.answers import answer_question as answer

    return answer(db, repository_id, question, session_context)
