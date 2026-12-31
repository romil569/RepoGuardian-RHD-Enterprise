"""Starts repository analyses from the chat and reports on them."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.db.models import ConversationMessage, DeploymentJob, Repository
from app.services.architecture_inference import architecture_payload
from app.services.github_sync import connect_repository
from app.services.job_runner import runner
from app.services.rhd import full_repository_review, initial_scan, parse_repository_input, repo_summary, repository_access_mode
from app.services.serverless_jobs import advance_rhd_job, create_analysis_job, job_payload
from app.services.sessions import ensure_public_session, record_message


def start_repository_analysis(db: Session, repository_input: str, session_id: str | None = None, conversation_id: str | None = None, requested_depth: str = "bounded", client: str | None = None) -> dict[str, Any]:
    parsed = parse_repository_input(repository_input)
    repo, created = connect_repository(db, parsed.full_name)
    session = ensure_public_session(db, repo.id, session_id or conversation_id, client)
    job = create_analysis_job(db, repo, {"session_id": session.id, "conversation_id": session.id, "requested_depth": requested_depth})
    record_message(db, session.id, repo.id, "system", f"Started analyzing {repo.full_name}.", {"job_id": job.id})
    db.commit()
    db.refresh(job)
    runner.wake()
    return {
        "analysis_job_id": job.id,
        "job_id": job.id,
        "repository_id": repo.id,
        "created": created,
        "conversation_id": session.id,
        "session_id": session.id,
        "status": job.status,
        "repository": repo_summary(db, repo),
        "access_mode": repository_access_mode(repo),
    }


def poll_repository_analysis(db: Session, job_id: str, advance: bool = True) -> dict[str, Any]:
    job = db.get(DeploymentJob, job_id)
    if not job:
        raise ValueError("Job not found")
    if advance and not runner.running and job.status in {"QUEUED", "RUNNING"}:
        payload = advance_rhd_job(db, job_id)
        db.refresh(job)
    else:
        payload = job_payload(job, include_result=True)
    response = _status_payload(db, job, payload)
    if job.status == "COMPLETED" and job.repository_id:
        _record_completion(db, job, response)
    return response


def _record_completion(db: Session, job: DeploymentJob, response: dict[str, Any]) -> None:
    session_id = str((job.payload or {}).get("session_id") or "")
    if not session_id:
        return
    recorded = db.query(ConversationMessage).filter_by(session_id=session_id, role="assistant").filter(ConversationMessage.metadata_json["job_id"].as_string() == job.id).first()
    if not recorded:
        record_message(db, session_id, job.repository_id, "assistant", f"Finished analyzing {response['repository']['full_name']}.", {"job_id": job.id, "completion_summary": response["completion_summary"]})
        db.commit()


def _status_payload(db: Session, job: DeploymentJob, payload: dict[str, Any]) -> dict[str, Any]:
    stored = job.payload or {}
    results = dict(stored.get("stage_results") or {})
    response: dict[str, Any] = {
        "job_id": job.id,
        "status": payload["status"],
        "current_stage": payload["stage"],
        "stage": payload["stage"],
        "stages": payload["stages"],
        "progress": payload["progress"],
        "message": payload["stage_label"],
        "started_at": payload["started_at"],
        "updated_at": job.completed_at or job.started_at or job.created_at,
        "error": payload["error"],
        "attempts": payload["attempts"],
        "stage_results": results,
        "conversation_id": stored.get("conversation_id"),
        "session_id": stored.get("session_id"),
        "bounded_initial_review": payload["bounded_initial_review"],
        "available_artifacts": [],
    }
    repo = db.get(Repository, job.repository_id) if job.repository_id else None
    if repo:
        response["repository"] = repo_summary(db, repo)
    if job.status == "COMPLETED" and repo:
        architecture = architecture_payload(db, repo.id)
        review = full_repository_review(db, repo.id)
        source = dict(results.get("source_analysis") or {})
        response |= {"available_artifacts": architecture["artifacts"], "architecture": architecture, "initial_scan": initial_scan(db, repo.id), "review": review}
        response["completion_summary"] = {
            "health": review["executive_assessment"]["state"],
            "health_score": review["executive_assessment"]["health_score"],
            "architecture": "Generated" if architecture["artifacts"] else "Insufficient evidence",
            "code_analyzed": f"{source.get('files_analyzed', 0)} files / {source.get('symbols_indexed', 0)} symbols",
            "source_note": source.get("reason"),
            "issues_analyzed": review["issue_backlog"]["total"],
            "prs_analyzed": review["pr_activity"]["total"],
        }
    return response
