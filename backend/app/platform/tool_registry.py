from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Callable

from sqlalchemy.orm import Session

from app.rag.agentic import retrieve_agentic_evidence
from app.services import rhd
from app.services.advanced_intelligence import repository_health, weekly_brief
from app.services.assessments import maintenance_review, release_readiness
from app.services.pr_intelligence import assess_pr_risk


class ToolSafety(StrEnum):
    READ = "read"
    ANALYZE = "analyze"
    RECOMMEND = "recommend"
    WRITE_GATED = "write_gated"


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    safety: ToolSafety
    input_schema: dict[str, Any]
    handler: Callable[[Session, dict[str, Any]], dict[str, Any]]
    requires_approval: bool = False
    tags: tuple[str, ...] = field(default_factory=tuple)


def _required(*names: str) -> dict[str, Any]:
    return {"type": "object", "required": list(names), "properties": {name: {"type": "string"} for name in names}}


def _repository_id(payload: dict[str, Any]) -> int:
    return int(payload["repository_id"])


def _connect_repository(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    return rhd.onboard_repository(db, str(payload["repository"]), run_sync=bool(payload.get("run_sync", False)))


def _sync_repository(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    from app.services.github_sync import sync_repository

    return sync_repository(db, _repository_id(payload))


def _full_review(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    return rhd.full_repository_review(db, _repository_id(payload))


def _search_repository(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    return retrieve_agentic_evidence(db, _repository_id(payload), str(payload["query"]), int(payload.get("top_k", 8)))


def _investigate_issue(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    from app.agents.workflows.investigation import InvestigationOrchestrator
    from app.db.models import Issue

    issue = db.query(Issue).filter_by(repository_id=_repository_id(payload), github_issue_number=int(payload["issue_number"])).one_or_none()
    if not issue:
        raise ValueError("Issue not found in this repository")
    return InvestigationOrchestrator(db).investigate_issue(issue.id)


def _health_review(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    return repository_health(db, _repository_id(payload))


def _daily_priorities(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    return {"priorities": rhd.top_actions(db, _repository_id(payload), int(payload.get("limit", 5)))}


def _answer_question(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    return rhd.answer_question(db, _repository_id(payload), str(payload["question"]))


def _release_readiness(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    return release_readiness(db, _repository_id(payload))


def _maintenance_review(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    return maintenance_review(db, _repository_id(payload))


def _pr_risk(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    return assess_pr_risk(db, _repository_id(payload), int(payload["pr_number"]), persist=False)


def _weekly_brief(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    return weekly_brief(db, _repository_id(payload))


def _review_queue(db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    from app.db.models import ActionRecommendation
    from app.services.action_recommendations import recommendation_dict

    rows = db.query(ActionRecommendation).filter_by(repository_id=_repository_id(payload)).order_by(ActionRecommendation.created_at.desc()).limit(25).all()
    return {"recommendations": [recommendation_dict(item) for item in rows]}


def _prepare_action(_db: Session, payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "status": "WRITE_GATED",
        "requires_approval": True,
        "requested_action": payload,
        "message": "RepoGuardian prepares external actions for human approval; it does not execute them from the tool registry.",
    }


def tool_registry() -> dict[str, ToolSpec]:
    repository_schema = _required("repository_id")
    return {
        "rhd_connect_repository": ToolSpec("rhd_connect_repository", "Connect a GitHub repository by owner/name or URL.", ToolSafety.ANALYZE, _required("repository"), _connect_repository, tags=("github", "repository")),
        "rhd_sync_repository": ToolSpec("rhd_sync_repository", "Synchronize repository issues, PRs, releases, and indexed evidence.", ToolSafety.ANALYZE, repository_schema, _sync_repository, tags=("github", "sync")),
        "rhd_full_review": ToolSpec("rhd_full_review", "Run a repository-scoped RHD review.", ToolSafety.ANALYZE, repository_schema, _full_review, tags=("rhd", "review")),
        "rhd_search_repository": ToolSpec("rhd_search_repository", "Search issues, pull requests, releases, documentation and source with BM25 and TF-IDF.", ToolSafety.READ, _required("repository_id", "query"), _search_repository, tags=("rag", "search")),
        "rhd_investigate_issue": ToolSpec("rhd_investigate_issue", "Investigate one synced issue by its GitHub number. Stores the result and may add a suggested action to the review queue.", ToolSafety.ANALYZE, _required("repository_id", "issue_number"), _investigate_issue, tags=("issue", "agent")),
        "rhd_health_review": ToolSpec("rhd_health_review", "Return repository health metrics.", ToolSafety.READ, repository_schema, _health_review, tags=("health",)),
        "rhd_daily_priorities": ToolSpec("rhd_daily_priorities", "Rank maintainer priorities from repository evidence.", ToolSafety.RECOMMEND, repository_schema, _daily_priorities, tags=("priorities", "manager")),
        "rhd_generate_report": ToolSpec("rhd_generate_report", "Answer an evidence-grounded RHD question.", ToolSafety.ANALYZE, _required("repository_id", "question"), _answer_question, tags=("rhd", "report")),
        "rhd_release_readiness": ToolSpec("rhd_release_readiness", "Run the release checklist with evidence for every check.", ToolSafety.READ, repository_schema, _release_readiness, tags=("release",)),
        "rhd_maintenance_review": ToolSpec("rhd_maintenance_review", "List maintenance findings from the source tree and backlog.", ToolSafety.READ, repository_schema, _maintenance_review, tags=("maintenance",)),
        "rhd_pr_risk": ToolSpec("rhd_pr_risk", "Rate one pull request by its changed files and what imports them.", ToolSafety.READ, _required("repository_id", "pr_number"), _pr_risk, tags=("pull-request", "risk")),
        "rhd_weekly_brief": ToolSpec("rhd_weekly_brief", "Summarize the last seven days with links.", ToolSafety.READ, repository_schema, _weekly_brief, tags=("brief",)),
        "rhd_get_review_queue": ToolSpec("rhd_get_review_queue", "List human-gated action recommendations.", ToolSafety.READ, repository_schema, _review_queue, tags=("governance", "review")),
        "rhd_prepare_action": ToolSpec("rhd_prepare_action", "Prepare but never execute a gated external action.", ToolSafety.WRITE_GATED, _required("repository_id", "action_type"), _prepare_action, requires_approval=True, tags=("governance", "write-gated")),
    }


def list_tools() -> list[dict[str, Any]]:
    return [
        {
            "name": spec.name,
            "description": spec.description,
            "safety": spec.safety.value,
            "input_schema": spec.input_schema,
            "requires_approval": spec.requires_approval,
            "tags": list(spec.tags),
        }
        for spec in tool_registry().values()
    ]


def execute_tool(db: Session, name: str, payload: dict[str, Any], approved: bool = False) -> dict[str, Any]:
    spec = tool_registry().get(name)
    if not spec:
        raise ValueError(f"Unknown RHD tool: {name}")
    if spec.safety is ToolSafety.WRITE_GATED and not approved:
        return {"status": "APPROVAL_REQUIRED", "tool": name, "safety": spec.safety.value}
    _validate_payload(spec, payload)
    return spec.handler(db, payload)


def _validate_payload(spec: ToolSpec, payload: dict[str, Any]) -> None:
    for field_name in spec.input_schema.get("required", []):
        if field_name not in payload:
            raise ValueError(f"Missing required field for {spec.name}: {field_name}")
    for field_name in ("repository_id", "issue_number", "pr_number", "top_k", "limit"):
        if field_name in payload and not str(payload[field_name]).isdigit():
            raise ValueError(f"{field_name} must be a positive whole number")
