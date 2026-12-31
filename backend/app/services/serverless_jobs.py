"""Repository analysis as a sequence of small, resumable stages.

Each stage does one real piece of work and stores its result, so progress shown to the
user is progress that happened. The same code runs in the local background thread, in
a worker process, and one stage per request on serverless hosting.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import or_, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import DeploymentJob, IndexedDocument, Repository
from app.github.ahead import ReadAhead, read_ahead
from app.github.client import GitHubNetworkError, GitHubRestService, GitHubServiceError
from app.services.advanced_intelligence import repository_health
from app.services.architecture_inference import generate_architecture_artifacts
from app.services.audit import log_audit_event
from app.services.github_sync import RepositorySync, SyncInProgressError, connect_repository, repository_sync_lock
from app.services.hdr_handoff import after_analysis
from app.services.report import save_report
from app.services.source_analysis import analyze_repository_source, read_before
from app.services.triage import open_triage

logger = logging.getLogger(__name__)
ANALYSIS_JOB = "v5_repository_analysis"
ACTIVE = ("QUEUED", "RUNNING")


# Reads that are already on their way, by repository. Only in this process: another one simply asks GitHub itself.
_ahead: dict[int, ReadAhead] = {}


def _stop_reading(repository_id: int | None) -> None:
    if repository_id is not None and (ahead := _ahead.pop(repository_id, None)):
        ahead.close()


def _connect(db: Session, repo: Repository, payload: dict[str, Any]) -> dict[str, Any]:
    if not settings.is_serverless:
        _stop_reading(repo.id)
        github = RepositorySync(db, repo.id).github
        if isinstance(github, GitHubRestService):
            _ahead[repo.id] = read_ahead(github, repo.full_name, repo.default_branch, dict((repo.sync_state or {}).get("cursors") or {}), read_before(repo))
    return {"repository": repo.full_name, "default_branch": repo.default_branch}


def _sync(step: str) -> Callable[[Session, Repository, dict[str, Any]], dict[str, Any]]:
    def run(db: Session, repo: Repository, payload: dict[str, Any]) -> dict[str, Any]:
        with repository_sync_lock(repo.id):
            return getattr(RepositorySync(db, repo.id, _ahead.get(repo.id)), step)()

    return run


def _read_source(db: Session, repo: Repository, payload: dict[str, Any]) -> dict[str, Any]:
    try:
        return {"status": "COMPLETED", **analyze_repository_source(db, repo.id, _ahead.get(repo.id))}
    except GitHubNetworkError:
        raise
    except GitHubServiceError as exc:
        # Issues and pull requests are already synced and useful, so carry on without the code.
        db.rollback()
        return {"status": "SKIPPED", "reason": str(exc), "files_analyzed": 0, "symbols_indexed": 0}


def _build_index(db: Session, repo: Repository, payload: dict[str, Any]) -> dict[str, Any]:
    sync = RepositorySync(db, repo.id)
    sync.complete()
    payload["bounded_initial_review"] = sync.bounded or bool((repo.profile or {}).get("limited"))
    return {"documents_indexed": db.query(IndexedDocument).filter_by(repository_id=repo.id).count(), "coverage": sync.coverage}


def _analyze(db: Session, repo: Repository, payload: dict[str, Any]) -> dict[str, Any]:
    health = repository_health(db, repo.id)
    return {"open_issues_triaged": len(open_triage(db, repo.id)), "health_state": health["health_state"], "health_score": health["overall_score"]}


def _architecture(db: Session, repo: Repository, payload: dict[str, Any]) -> dict[str, Any]:
    result = generate_architecture_artifacts(db, repo.id, conversation_id=payload.get("conversation_id") or None)
    return {"status": result["status"], "repository_id": repo.id, "evidence_version": result["evidence_version"], "artifact_count": len(result["artifacts"]), "artifact_titles": [str(item["title"]) for item in result["artifacts"]]}


def _save_report(db: Session, repo: Repository, payload: dict[str, Any]) -> dict[str, Any]:
    """Look up every source that the report cites, instead of assuming they exist, then keep the report."""
    row = save_report(db, repo)
    return {"checked": len(row.content["sources"]), "missing": 0, "report_id": row.id, "statements": sum(len(part["statements"]) for part in row.content["sections"])}


# (stage, message shown while it runs, key of its stored result, work)
STAGES: tuple[tuple[str, str, str, Callable[[Session, Repository, dict[str, Any]], dict[str, Any]]], ...] = (
    ("CONNECT", "Checking the repository", "connection", _connect),
    ("SYNC_ISSUES", "Reading issues and comments", "issues", _sync("issues")),
    ("SYNC_PULL_REQUESTS", "Reading pull requests and changed files", "pull_requests", _sync("pull_requests")),
    ("SYNC_RELEASES", "Reading releases", "releases", _sync("releases")),
    ("SYNC_COMMITS", "Reading recent commits", "commits", _sync("commits")),
    ("READ_SOURCE", "Reading source files", "source_analysis", _read_source),
    ("BUILD_INDEX", "Building the search index", "index", _build_index),
    ("ANALYZE", "Triaging issues and measuring health", "analysis", _analyze),
    ("GENERATE_ARCHITECTURE", "Drawing the architecture", "architecture", _architecture),
    ("VALIDATE_EVIDENCE", "Checking that every source exists", "evidence", _save_report),
)
RHD_ANALYSIS_STAGES = [*(stage[0] for stage in STAGES), "READY"]
STAGE_MESSAGES = {stage[0]: stage[1] for stage in STAGES} | {"READY": "Analysis complete"}


def _new_job_id() -> str:
    return str(uuid.uuid4())


def create_analysis_job(db: Session, repo: Repository, payload: dict[str, Any] | None = None) -> DeploymentJob:
    """Queue an analysis, or return the one already running for this repository."""
    active = db.query(DeploymentJob).filter(DeploymentJob.repository_id == repo.id, DeploymentJob.job_type == ANALYSIS_JOB, DeploymentJob.status.in_(ACTIVE)).order_by(DeploymentJob.created_at.desc()).first()
    if active:
        return active
    job_id = _new_job_id()
    job = DeploymentJob(
        id=job_id, repository_id=repo.id, job_type=ANALYSIS_JOB, payload={"repository": repo.full_name, "stage_results": {}} | (payload or {}), status="QUEUED", stage=STAGES[0][0], progress=0,
        max_attempts=max(settings.job_max_retries, 1), correlation_id=f"analysis:{repo.id}:{job_id}", created_at=datetime.now(UTC),
    )
    db.add(job)
    db.flush()
    return job


def create_rhd_onboarding_job(db: Session, repository_input: str, run_sync: bool) -> dict[str, Any]:
    from app.services.rhd import full_repository_review, initial_scan, parse_repository_input, repo_summary, repository_access_mode

    repo, created = connect_repository(db, parse_repository_input(repository_input).full_name)
    result: dict[str, Any] = {"created": created, "repository": repo_summary(db, repo), "access_mode": repository_access_mode(repo)}
    if not run_sync:
        return result | {"status": "connected", "rhd_status": "READY", "initial_scan": initial_scan(db, repo.id), "review": full_repository_review(db, repo.id)}
    job = create_analysis_job(db, repo)
    db.commit()
    return result | {"status": "JOB_QUEUED", "job": job_payload(job)}


def job_payload(job: DeploymentJob, include_result: bool = False) -> dict[str, Any]:
    payload = job.payload or {}
    current = RHD_ANALYSIS_STAGES.index(job.stage) if job.stage in RHD_ANALYSIS_STAGES else 0
    results = payload.get("stage_results") or {}
    stages = []
    for index, (name, label, key, _) in enumerate(STAGES):
        state = "DONE" if index < current else "FAILED" if index == current and job.status == "FAILED" else "RUNNING" if index == current else "WAITING"
        if state == "DONE" and isinstance(results.get(key), dict) and results[key].get("status") == "SKIPPED":
            state = "SKIPPED"
        stages.append({"name": name, "label": label, "status": state, "result": results.get(key)})
    response = {
        "id": job.id, "repository_id": job.repository_id, "job_type": job.job_type, "status": job.status, "stage": job.stage, "stage_label": STAGE_MESSAGES.get(job.stage or "", job.stage or "Queued"),
        "progress": job.progress, "error": job.error, "attempts": job.attempts, "max_attempts": job.max_attempts, "created_at": job.created_at, "started_at": job.started_at, "completed_at": job.completed_at,
        "bounded_initial_review": bool(payload.get("bounded_initial_review")), "stage_results": results, "stages": stages,
    }
    if include_result and job.status == "COMPLETED" and job.repository_id:
        response["ready"] = True
    return response


def _claim(db: Session, job_id: str) -> bool:
    """Take the job's lease in one statement, so two processes cannot run the same stage."""
    now = datetime.now(UTC)
    seconds = min(settings.job_timeout_seconds, settings.serverless_job_lease_seconds) if settings.is_serverless else settings.job_timeout_seconds
    claimed = db.execute(
        update(DeploymentJob)
        .where(DeploymentJob.id == job_id, DeploymentJob.status.in_(ACTIVE), or_(DeploymentJob.lease_until.is_(None), DeploymentJob.lease_until < now))
        .values(status="RUNNING", lease_until=now + timedelta(seconds=seconds), attempts=DeploymentJob.attempts + 1)
        .execution_options(synchronize_session=False)
    )
    db.commit()
    return claimed.rowcount == 1


def advance_rhd_job(db: Session, job_id: str) -> dict[str, Any]:
    """Run one stage. `attempts` counts tries of the current stage and restarts at each new one."""
    job = db.get(DeploymentJob, job_id)
    if not job:
        raise ValueError("Job not found")
    if job.status not in ACTIVE or not _claim(db, job_id):
        db.refresh(job)
        return job_payload(job, include_result=True)
    db.refresh(job)
    job.started_at = job.started_at or datetime.now(UTC)
    try:
        _run_current_stage(db, job)
        job.error = None
        job.attempts = 0
        job.status = "COMPLETED" if job.stage == "READY" else "QUEUED"
    except Exception as exc:
        db.rollback()
        job = db.get(DeploymentJob, job_id)
        known = isinstance(exc, (GitHubServiceError, SyncInProgressError))
        if not known:
            logger.exception("analysis stage failed", extra={"job_id": job_id, "stage": job.stage})
        job.error = str(exc) if known else f"An internal error stopped this step ({type(exc).__name__}). The server log has the details."
        permanent = isinstance(exc, GitHubServiceError) and not isinstance(exc, GitHubNetworkError)
        job.status = "FAILED" if permanent or job.attempts >= job.max_attempts else "QUEUED"
    job.lease_until = None
    if job.status in {"COMPLETED", "FAILED"}:
        _stop_reading(job.repository_id)
        job.completed_at = datetime.now(UTC)
        name = str((job.payload or {}).get("repository") or "repository")
        summary = f"Completed analysis of {name}." if job.status == "COMPLETED" else f"Analysis of {name} failed: {job.error}"
        log_audit_event(db, f"ANALYSIS_{job.status}", summary, repository_id=job.repository_id, metadata={"job_id": job.id, "stage": job.stage})
    db.commit()
    if job.status == "COMPLETED":
        # The report is saved by now. HDR is optional, so nothing that happens here can change it.
        after_analysis(db, job.repository_id)
    db.refresh(job)
    return job_payload(job, include_result=True)


def _run_current_stage(db: Session, job: DeploymentJob) -> None:
    repo = db.get(Repository, job.repository_id) if job.repository_id else None
    if not repo:
        raise RuntimeError("The repository was removed while it was being analyzed")
    index = next((position for position, stage in enumerate(STAGES) if stage[0] == job.stage), 0)
    _, _, key, work = STAGES[index]
    payload = dict(job.payload or {})
    result = work(db, repo, payload)
    payload["stage_results"] = dict(payload.get("stage_results") or {}) | {key: result}
    job.payload = payload
    job.stage = RHD_ANALYSIS_STAGES[index + 1]
    job.progress = round(100 * (index + 1) / len(STAGES))
