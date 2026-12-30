from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import client_id, repository_or_404
from app.db.models import ActionRecommendation, DeploymentJob, PublicSession, Repository
from app.db.session import get_db
from app.services.architecture_inference import architecture_payload, generate_architecture_artifacts
from app.services.audit import log_audit_event
from app.services.repository_analysis_orchestrator import poll_repository_analysis, start_repository_analysis
from app.services.repository_data import delete_conversation
from app.services.rhd import parse_repository_input
from app.services.serverless_jobs import ACTIVE, ANALYSIS_JOB, STAGE_MESSAGES
from app.services.v5_workspace import capability_status, conversation_detail, conversation_history, find_conversation, workspace_summary

router = APIRouter(prefix="/api/v5", tags=["rhd-v5-workspace"])


class RepositoryAnalyzeRequest(BaseModel):
    repository: str = Field(max_length=500)
    conversation_id: str | None = Field(default=None, max_length=64)
    session_id: str | None = Field(default=None, max_length=64)
    requested_depth: str = Field(default="bounded", max_length=32)


class ConversationUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=120)


@router.get("/workspace")
def rhd_v5_workspace(db: Session = Depends(get_db), client: str | None = Depends(client_id)) -> dict[str, object]:
    return workspace_summary(db, client)


@router.get("/conversations")
def rhd_v5_conversations(limit: int = 20, db: Session = Depends(get_db), client: str | None = Depends(client_id), search: str | None = None, repository_id: int | None = None) -> dict[str, object]:
    return {"conversations": conversation_history(db, max(1, min(limit, 100)), client, search[:200] if search else None, repository_id)}


def _conversation(conversation_id: str, db: Session = Depends(get_db), client: str | None = Depends(client_id)) -> PublicSession:
    session = find_conversation(db, conversation_id, client)
    if not session:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return session


@router.get("/conversations/{conversation_id}")
def read_conversation(session: PublicSession = Depends(_conversation), db: Session = Depends(get_db)) -> dict[str, object]:
    return conversation_detail(db, session)


@router.patch("/conversations/{conversation_id}")
def rename_conversation(request: ConversationUpdate, session: PublicSession = Depends(_conversation), db: Session = Depends(get_db)) -> dict[str, object]:
    session.metadata_json = dict(session.metadata_json or {}) | {"title": request.title.strip()}
    db.commit()
    return {"id": session.id, "title": request.title.strip()}


@router.delete("/conversations/{conversation_id}", status_code=204)
def remove_conversation(session: PublicSession = Depends(_conversation), db: Session = Depends(get_db)) -> Response:
    repository_id = session.repository_id
    delete_conversation(db, session)
    log_audit_event(db, "CONVERSATION_DELETED", "Deleted a conversation.", repository_id=repository_id, actor="local-maintainer")
    db.commit()
    return Response(status_code=204)


@router.post("/repositories/analyze")
def rhd_v5_analyze_repository(request: RepositoryAnalyzeRequest, db: Session = Depends(get_db), client: str | None = Depends(client_id)) -> dict[str, object]:
    try:
        parse_repository_input(request.repository)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return start_repository_analysis(db, request.repository, request.session_id, request.conversation_id, request.requested_depth, client if isinstance(client, str) else None)


@router.get("/jobs/{job_id}")
def rhd_v5_job_status(job_id: str, db: Session = Depends(get_db)) -> dict[str, object]:
    try:
        return poll_repository_analysis(db, job_id, advance=True)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/repositories/{repository_id}/architecture")
def rhd_v5_architecture(repository_id: int, db: Session = Depends(get_db)) -> dict[str, object]:
    repository_or_404(db, repository_id)
    payload = architecture_payload(db, repository_id)
    if not payload["artifacts"]:
        generate_architecture_artifacts(db, repository_id)
        payload = architecture_payload(db, repository_id)
    return payload


@router.get("/notifications")
def notifications(db: Session = Depends(get_db)) -> dict[str, object]:
    """Things that need a person: decisions waiting, analyses running or failed."""
    names = dict(db.query(Repository.id, Repository.full_name).all())
    items: list[dict[str, object]] = []
    for row in db.query(ActionRecommendation).filter(ActionRecommendation.status == "PENDING", ActionRecommendation.action_type != "NO_ACTION").order_by(ActionRecommendation.created_at.desc()).limit(20):
        items.append({"id": f"action-{row.id}", "kind": "decision", "title": f"Decision needed on issue #{row.issue.github_issue_number}", "detail": row.reason, "repository": names.get(row.repository_id), "href": f"/review-queue?item={row.id}", "at": row.created_at})
    seen: set[int | None] = set()
    for job in db.query(DeploymentJob).filter_by(job_type=ANALYSIS_JOB).order_by(DeploymentJob.created_at.desc()).limit(50):
        if job.repository_id in seen:
            continue  # only the latest analysis of each repository matters
        seen.add(job.repository_id)
        if job.status in ACTIVE:
            items.append({"id": f"job-{job.id}-running", "kind": "running", "title": f"Analyzing {names.get(job.repository_id)}", "detail": STAGE_MESSAGES.get(job.stage or "", ""), "repository": names.get(job.repository_id), "href": f"/repositories?job={job.id}", "at": job.created_at})
        elif job.status == "FAILED":
            items.append({"id": f"job-{job.id}-failed", "kind": "failed", "title": f"Analysis of {names.get(job.repository_id)} failed", "detail": job.error, "repository": names.get(job.repository_id), "href": "/repositories", "at": job.completed_at})
    return {"items": items, "needs_decision": sum(1 for item in items if item["kind"] == "decision")}


@router.get("/capabilities")
def rhd_v5_capabilities() -> dict[str, object]:
    return capability_status()
