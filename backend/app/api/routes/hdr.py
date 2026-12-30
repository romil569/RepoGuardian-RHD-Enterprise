from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import block_in_public_mode, require_repository
from app.db.models import DeploymentJob, Repository
from app.db.session import get_db
from app.services.hdr_handoff import HandoffError, available, create_handoff, overview, set_mode
from app.services.serverless_jobs import ACTIVE, ANALYSIS_JOB

router = APIRouter(prefix="/api/repositories/{repository_id}/hdr", tags=["hdr"])


class ModeRequest(BaseModel):
    mode: Literal["REPORT_ONLY", "REPORT_AND_FIX"]


@router.get("")
def read_hdr(repo: Repository = Depends(require_repository), db: Session = Depends(get_db)) -> dict[str, object]:
    return overview(db, repo)


@router.patch("/mode", dependencies=[Depends(block_in_public_mode)])
def change_mode(request: ModeRequest, repo: Repository = Depends(require_repository), db: Session = Depends(get_db)) -> dict[str, object]:
    if not available():
        raise HTTPException(status_code=409, detail="HDR works with RepoGuardian on your own computer only.")
    set_mode(db, repo, request.mode)
    return overview(db, repo)


@router.post("/handoff", dependencies=[Depends(block_in_public_mode)])
def send_to_hdr(repo: Repository = Depends(require_repository), db: Session = Depends(get_db)) -> dict[str, object]:
    """Uses the finished report. RHD does not run again."""
    if db.query(DeploymentJob).filter(DeploymentJob.repository_id == repo.id, DeploymentJob.job_type == ANALYSIS_JOB, DeploymentJob.status.in_(ACTIVE)).first():
        raise HTTPException(status_code=409, detail="An analysis is running. Send the report to HDR when it is finished.")
    try:
        create_handoff(db, repo)
    except HandoffError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return overview(db, repo)
