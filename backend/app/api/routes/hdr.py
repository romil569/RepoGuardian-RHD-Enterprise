from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import block_in_public_mode, require_repository
from app.db.models import DeploymentJob, Repository
from app.db.session import get_db
from app.services import hdr_session, hdr_setup
from app.services.audit import log_audit_event
from app.services.hdr_handoff import HandoffError, available, create_handoff, overview, read_choice, ready_folder, report_text, save_choice, set_mode
from app.services.hdr_session import SessionError
from app.services.serverless_jobs import ACTIVE, ANALYSIS_JOB

router = APIRouter(prefix="/api/repositories/{repository_id}/hdr", tags=["hdr"])


class ModeRequest(BaseModel):
    mode: Literal["REPORT_ONLY", "REPORT_AND_FIX"]


class ConnectRequest(BaseModel):
    clone: str = Field(default="", max_length=1000)
    model: str = Field(min_length=1, max_length=120, pattern=r"^[\w.:/-]+$")
    plan_only: bool = False
    speed: Literal["fast", "careful"] = "fast"


class ApproveRequest(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=200)
    run_tests: bool = False


class CommitRequest(BaseModel):
    id: str = Field(max_length=60)
    print: str = Field(min_length=64, max_length=64, description="The checksum of the change that was shown.")


@router.get("")
def read_hdr(repo: Repository = Depends(require_repository), db: Session = Depends(get_db)) -> dict[str, object]:
    return overview(db, repo)


@router.patch("/mode", dependencies=[Depends(block_in_public_mode)])
def change_mode(request: ModeRequest, repo: Repository = Depends(require_repository), db: Session = Depends(get_db)) -> dict[str, object]:
    if not available():
        raise HTTPException(status_code=409, detail="HDR works with RepoGuardian on your own computer only.")
    set_mode(db, repo, request.mode)
    return overview(db, repo)


def _no_analysis(db: Session, repo: Repository) -> None:
    if db.query(DeploymentJob).filter(DeploymentJob.repository_id == repo.id, DeploymentJob.job_type == ANALYSIS_JOB, DeploymentJob.status.in_(ACTIVE)).first():
        raise HTTPException(status_code=409, detail="An analysis is running. Send the report to HDR when it is finished.")


@router.post("/handoff", dependencies=[Depends(block_in_public_mode)])
def send_to_hdr(repo: Repository = Depends(require_repository), db: Session = Depends(get_db)) -> dict[str, object]:
    """Uses the finished report. RHD does not run again."""
    _no_analysis(db, repo)
    try:
        create_handoff(db, repo)
    except HandoffError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return overview(db, repo)


# A local model, steered from the app. Everything below works only on the person's own computer.

def own_computer() -> None:
    if not available():
        raise HTTPException(status_code=409, detail="HDR works with RepoGuardian on your own computer only.")


local = [Depends(block_in_public_mode), Depends(own_computer)]


def _session(repo: Repository) -> hdr_session.Session:
    found = hdr_session.current(repo.id)
    if not found:
        raise HTTPException(status_code=409, detail="HDR is not connected. Connect it first.")
    return found


@router.get("/setup", dependencies=local)
def read_setup(repo: Repository = Depends(require_repository)) -> dict[str, object]:
    """What this computer has: memory, Ollama, models and copies of the repository. Nothing is changed or downloaded."""
    ram, card, choice = hdr_setup.memory(), hdr_setup.graphics(), read_choice(repo.id)
    version = hdr_setup.ollama_version()
    clones = hdr_setup.find_clones(repo.full_name)
    if choice.get("clone") and choice["clone"] not in clones:
        if hdr_setup.is_clone_of(Path(str(choice["clone"])), repo.full_name):
            clones.insert(0, str(choice["clone"]))
        else:  # a wrong folder that was typed once is not offered again
            choice = {name: value for name, value in choice.items() if name != "clone"}
    return {"memory": ram, "graphics": card, "ollama": version, "models": hdr_setup.installed_models() if version else [], "suggestions": {speed: hdr_setup.suggest(ram, card, speed) for speed in ("fast", "careful")}, "clones": clones, "choice": choice}


@router.post("/clone", dependencies=local)
def get_a_copy(repo: Repository = Depends(require_repository)) -> dict[str, str]:
    try:
        return {"clone": hdr_setup.make_clone(repo.full_name)}
    except HandoffError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/session", dependencies=local)
def read_session(repo: Repository = Depends(require_repository)) -> dict[str, object] | None:
    found = hdr_session.current(repo.id)
    return found.view() if found else None


@router.post("/session", dependencies=local)
def connect(request: ConnectRequest, repo: Repository = Depends(require_repository), db: Session = Depends(get_db)) -> dict[str, object]:
    _no_analysis(db, repo)
    try:
        folder = ready_folder(db, repo)
        session = hdr_session.open_session(repo.id, repo.full_name, folder, request.clone, request.model, request.plan_only, request.speed)
        save_choice(repo.id, request.model_dump())
    except (HandoffError, SessionError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    log_audit_event(db, "HDR_CONNECTED", f"Asked HDR to connect to {repo.full_name}.", actor="local-maintainer", repository_id=repo.id, metadata={"model": request.model, "plan_only": request.plan_only, "speed": request.speed})
    db.commit()
    return session.view()


@router.delete("/session", dependencies=local)
def disconnect(repo: Repository = Depends(require_repository)) -> dict[str, bool]:
    hdr_session.close_session(repo.id)
    return {"connected": False}


@router.post("/session/approve", dependencies=local)
def approve(request: ApproveRequest, repo: Repository = Depends(require_repository), db: Session = Depends(get_db)) -> dict[str, object]:
    session = _act(repo, lambda found: found.approve(request.ids, request.run_tests))
    if not session.plan_only:
        _record(db, repo, "HDR_FIXES_APPROVED", f"Approved {', '.join(request.ids)} for HDR in {repo.full_name}.", {"run_tests": request.run_tests})
    return session.view()


@router.post("/session/commit", dependencies=local)
def commit(request: CommitRequest, repo: Repository = Depends(require_repository), db: Session = Depends(get_db)) -> dict[str, object]:
    session = _act(repo, lambda found: found.commit(request.id, request.print))
    _record(db, repo, "HDR_COMMIT_APPROVED", f"Approved the local commit for {request.id} in {repo.full_name}.", {"id": request.id})
    return session.view()


@router.post("/session/{action}", dependencies=local)
def steer(action: Literal["stop", "undo", "redo", "next", "again", "read-more", "careful"], repo: Repository = Depends(require_repository), db: Session = Depends(get_db)) -> dict[str, object]:
    work = {"stop": lambda found: found.stop(), "undo": lambda found: found.undo(), "redo": lambda found: found.undo(redo=True), "next": lambda found: found.go_on(), "again": lambda found: found.again(), "read-more": lambda found: found.read_more(), "careful": lambda found: found.try_careful()}
    session = _act(repo, work[action])
    if action in {"undo", "redo"}:
        _record(db, repo, "HDR_COMMIT_UNDONE" if action == "undo" else "HDR_COMMIT_REDONE", f"{'Took back' if action == 'undo' else 'Put back'} a local HDR commit in {repo.full_name}.", {})
    return session.view()


@router.get("/report.md", dependencies=local, response_class=PlainTextResponse)
def read_fix_report(repo: Repository = Depends(require_repository)) -> PlainTextResponse:
    text = report_text(repo.id)
    if text is None:
        raise HTTPException(status_code=404, detail="HDR has not written a fix report yet.")
    return PlainTextResponse(text, headers={"Content-Disposition": 'attachment; filename="hdr-report.md"'})


def _act(repo: Repository, work: Callable[[hdr_session.Session], None]) -> hdr_session.Session:
    session = _session(repo)
    try:
        work(session)
    except SessionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return session


def _record(db: Session, repo: Repository, kind: str, text: str, metadata: dict[str, object]) -> None:
    log_audit_event(db, kind, text, actor="local-maintainer", repository_id=repo.id, metadata=metadata)
    db.commit()
