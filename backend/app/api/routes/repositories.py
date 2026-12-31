from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import block_in_public_mode, repository_or_404, require_repository
from app.db.models import DeploymentJob, Issue, PullRequest, Release, Repository, SavedReport
from app.db.session import get_db
from app.rag.retriever import search_repository_history
from app.services.assessments import maintenance_review, release_readiness
from app.services.audit import log_audit_event
from app.services.github_sync import connect_repository, sync_repository
from app.services.pr_intelligence import assess_pr_risk
from app.services.repository_data import delete_repository, recent_activity
from app.services.report import ReportError, build_report, import_report, summary, to_markdown
from app.services.rhd import parse_repository_input, repo_summary, repository_access_mode
from app.services.serverless_jobs import ACTIVE, ANALYSIS_JOB, job_payload
from app.services.triage import IssueTriage, triage_repository

# Every synced item has to fit, because the pages count what they receive.
MAX_LISTED = 5000
router = APIRouter(prefix="/api/repositories", tags=["repositories"])
reports_router = APIRouter(prefix="/api/reports", tags=["reports"])


class ConnectRepositoryRequest(BaseModel):
    repository: str = Field(max_length=500)


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=25)


def repo_dict(repo: Repository) -> dict[str, object]:
    return {
        "id": repo.id,
        "github_id": repo.github_id,
        "owner": repo.owner,
        "name": repo.name,
        "full_name": repo.full_name,
        "description": repo.description,
        "html_url": repo.html_url,
        "default_branch": repo.default_branch,
        "language": repo.language,
        "stars": repo.stars,
        "is_private": repo.is_private,
        "created_at": repo.created_at,
        "updated_at": repo.updated_at,
        "last_synced_at": repo.last_synced_at,
        "access_mode": repository_access_mode(repo),
    }


def issue_dict(issue: Issue, triage: IssueTriage | None = None) -> dict[str, object]:
    latest = max(issue.investigations, key=lambda item: item.id, default=None)
    result: dict[str, object] = {
        "id": issue.id,
        "repository_id": issue.repository_id,
        "github_issue_number": issue.github_issue_number,
        "title": issue.title,
        "body": issue.body,
        "state": issue.state,
        "author": issue.author,
        "labels": issue.labels,
        "html_url": issue.html_url,
        "analysis_status": issue.analysis_status,
        "last_investigation_id": latest.id if latest else None,
        "classification": triage.category if triage else latest.classification if latest else None,
        "priority": triage.level if triage else latest.priority if latest else None,
        "escalation": triage.decision if triage else latest.escalation_decision if latest else None,
        "created_at": issue.created_at,
        "updated_at": issue.updated_at,
        "closed_at": issue.closed_at,
        "last_synced_at": issue.last_synced_at,
    }
    if triage:
        result |= {
            "priority_score": triage.priority["priority_score"],
            "priority_signals": triage.priority["signals"],
            "completeness_score": triage.completeness["score"],
            "duplicate_state": triage.duplicates["duplicate_state"],
            "security_state": triage.security["security_state"],
            "release_state": triage.release["regression_state"],
            "comment_count": triage.comment_count,
        }
    return result


def pr_dict(pr: PullRequest) -> dict[str, object]:
    return {
        "id": pr.id,
        "repository_id": pr.repository_id,
        "github_pr_number": pr.github_pr_number,
        "title": pr.title,
        "body": pr.body,
        "state": pr.state,
        "author": pr.author,
        "is_draft": pr.is_draft,
        "labels": pr.labels or [],
        "changed_files": len(pr.files) if pr.files is not None else None,
        "html_url": pr.html_url,
        "created_at": pr.created_at,
        "updated_at": pr.updated_at,
        "merged_at": pr.merged_at,
    }


def release_dict(release: Release) -> dict[str, object]:
    return {"id": release.id, "repository_id": release.repository_id, "tag": release.tag, "name": release.name, "body": release.body, "html_url": release.html_url, "published_at": release.published_at}


@router.post("/connect")
def connect(request: ConnectRepositoryRequest, db: Session = Depends(get_db)) -> dict[str, object]:
    try:
        parsed = parse_repository_input(request.repository)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    repo, created = connect_repository(db, parsed.full_name)
    log_audit_event(db, "REPOSITORY_CONNECTED", f"Connected repository {repo.full_name}.", repository_id=repo.id, metadata={"created": created})
    db.commit()
    db.refresh(repo)
    return {"status": "connected", "created": created, "repository": repo_dict(repo), "access_mode": repository_access_mode(repo)}


@router.get("")
def list_repositories(db: Session = Depends(get_db)) -> list[dict[str, object]]:
    return [repo_summary(db, repo) for repo in db.query(Repository).order_by(Repository.last_synced_at.desc().nullslast(), Repository.id.desc()).limit(200)]


@router.get("/{repository_id}")
def get_repository(repo: Repository = Depends(require_repository), db: Session = Depends(get_db)) -> dict[str, object]:
    return repo_dict(repo) | repo_summary(db, repo)


@router.delete("/{repository_id}", dependencies=[Depends(block_in_public_mode)])
def remove_repository(repo: Repository = Depends(require_repository), db: Session = Depends(get_db)) -> dict[str, object]:
    if db.query(DeploymentJob.id).filter(DeploymentJob.repository_id == repo.id, DeploymentJob.status.in_(ACTIVE)).first():
        raise HTTPException(status_code=409, detail="This repository is being analyzed. Wait for the analysis to finish, then remove it")
    name = repo.full_name
    delete_repository(db, repo)
    log_audit_event(db, "REPOSITORY_DELETED", f"Removed the local data of {name}. GitHub was not changed.", actor="local-maintainer")
    db.commit()
    return {"status": "removed", "full_name": name}


@router.post("/{repository_id}/sync")
def sync(repository_id: int, db: Session = Depends(get_db)) -> dict[str, object]:
    repo = repository_or_404(db, repository_id)
    result = sync_repository(db, repo.id)
    log_audit_event(db, "REPOSITORY_SYNCED", f"Synchronized repository {repo.full_name}.", repository_id=repo.id, metadata={"documents_indexed": result.get("documents_indexed", 0)})
    db.commit()
    return result


@router.get("/{repository_id}/issues")
def list_issues(repo: Repository = Depends(require_repository), limit: int = Query(MAX_LISTED, ge=1, le=MAX_LISTED), state: str | None = Query(None, pattern="^(OPEN|CLOSED)$"), db: Session = Depends(get_db)) -> list[dict[str, object]]:
    triage = triage_repository(db, repo.id)
    query = db.query(Issue).filter_by(repository_id=repo.id)
    if state:
        query = query.filter(Issue.state == state)
    return [issue_dict(issue, triage.get(issue.id)) for issue in query.order_by(Issue.github_issue_number.desc()).limit(limit)]


@router.get("/{repository_id}/pull-requests")
def list_pull_requests(repo: Repository = Depends(require_repository), db: Session = Depends(get_db)) -> list[dict[str, object]]:
    rows = []
    for pr in db.query(PullRequest).filter_by(repository_id=repo.id).order_by(PullRequest.github_pr_number.desc()).limit(MAX_LISTED):
        row = pr_dict(pr)
        if pr.state == "OPEN":
            risk = assess_pr_risk(db, repo.id, pr.github_pr_number, persist=False)
            row |= {"risk_level": risk["risk_level"], "risk_score": risk["risk_score"], "risk_basis": risk["basis"]}
        rows.append(row)
    return rows


@router.get("/{repository_id}/releases")
def list_releases(repo: Repository = Depends(require_repository), db: Session = Depends(get_db)) -> list[dict[str, object]]:
    return [release_dict(release) for release in db.query(Release).filter_by(repository_id=repo.id).order_by(Release.published_at.desc().nullslast())]


@router.get("/{repository_id}/readiness")
def readiness(repo: Repository = Depends(require_repository), db: Session = Depends(get_db)) -> dict[str, object]:
    return release_readiness(db, repo.id)


@router.get("/{repository_id}/maintenance")
def maintenance(repo: Repository = Depends(require_repository), db: Session = Depends(get_db)) -> dict[str, object]:
    return maintenance_review(db, repo.id)


@router.get("/{repository_id}/activity")
def activity(repo: Repository = Depends(require_repository), limit: int = Query(20, ge=1, le=100), db: Session = Depends(get_db)) -> dict[str, object]:
    return {"items": recent_activity(db, repo.id, limit)}


@router.get("/{repository_id}/latest-analysis")
def latest_analysis(repo: Repository = Depends(require_repository), db: Session = Depends(get_db)) -> dict[str, object]:
    job = db.query(DeploymentJob).filter_by(repository_id=repo.id, job_type=ANALYSIS_JOB).order_by(DeploymentJob.created_at.desc()).first()
    return {"job": job_payload(job) if job else None}


@router.get("/{repository_id}/report")
def current_report(repo: Repository = Depends(require_repository), db: Session = Depends(get_db)) -> dict[str, object]:
    """The report for the data as it is now. Saved ones are under /api/reports."""
    return build_report(db, repo.id)


@router.get("/{repository_id}/report.md")
def report(repo: Repository = Depends(require_repository), db: Session = Depends(get_db)) -> Response:
    now = datetime.now(UTC)
    name = f"repoguardian-{repo.owner}-{repo.name}-{now:%Y%m%d}.md"
    return Response(to_markdown(build_report(db, repo.id, now)), media_type="text/markdown; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.post("/{repository_id}/search")
def search(repository_id: int, request: SearchRequest, db: Session = Depends(get_db)) -> list[dict[str, object]]:
    repository_or_404(db, repository_id)
    return [result.__dict__ for result in search_repository_history(db, repository_id, request.query, request.top_k)]


def _saved(report_id: str, db: Session = Depends(get_db)) -> SavedReport:
    row = db.get(SavedReport, report_id)
    if not row:
        raise HTTPException(status_code=404, detail="This report is no longer saved here")
    return row


@reports_router.get("")
def list_reports(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), db: Session = Depends(get_db)) -> dict[str, object]:
    rows = db.query(SavedReport).order_by(SavedReport.created_at.desc(), SavedReport.id)
    return {"total": rows.count(), "items": [summary(row) for row in rows.limit(limit).offset(offset)]}


@reports_router.post("/import", dependencies=[Depends(block_in_public_mode)])
def import_saved_report(data: Any = Body(...), db: Session = Depends(get_db)) -> dict[str, object]:
    try:
        row = import_report(db, data)
    except ReportError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    log_audit_event(db, "REPORT_IMPORTED", f"Imported a report about {row.full_name}.", actor="local-maintainer")
    db.commit()
    return summary(row)


@reports_router.get("/{report_id}")
def get_report(row: SavedReport = Depends(_saved)) -> dict[str, object]:
    return summary(row) | {"report": row.content}


@reports_router.get("/{report_id}/export")
def export_report(format: str = Query("json", pattern="^(json|md)$"), row: SavedReport = Depends(_saved)) -> Response:
    name = f"repoguardian-{row.full_name.replace('/', '-')}-{row.content['created_at'][:10].replace('-', '')}.{format}"
    body, kind = (to_markdown(row.content), "text/markdown") if format == "md" else (json.dumps(row.content, ensure_ascii=False, indent=2), "application/json")
    return Response(body, media_type=f"{kind}; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{name}"'})


@reports_router.delete("/{report_id}", dependencies=[Depends(block_in_public_mode)])
def delete_report(row: SavedReport = Depends(_saved), db: Session = Depends(get_db)) -> dict[str, object]:
    log_audit_event(db, "REPORT_DELETED", f"Deleted a saved report about {row.full_name}.", actor="local-maintainer")
    db.delete(row)
    db.commit()
    return {"status": "deleted"}
