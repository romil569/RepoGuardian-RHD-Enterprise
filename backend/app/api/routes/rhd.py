from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import client_id, repository_or_404, require_repository
from app.core.config import settings
from app.db.models import Repository
from app.db.session import get_db
from app.services.audit import log_audit_event
from app.services.rhd import answer_question, full_repository_review, initial_scan, onboard_repository, parse_repository_input, route_intent
from app.services.serverless_jobs import create_rhd_onboarding_job
from app.services.sessions import ensure_public_session, record_message, session_context

router = APIRouter(prefix="/api/rhd", tags=["rhd"])


class RepositoryInputRequest(BaseModel):
    repository: str = Field(max_length=500)
    run_sync: bool = True


class RHDQueryRequest(BaseModel):
    repository_id: int
    question: str = Field(max_length=4000)
    session_context: dict[str, object] | None = None
    session_id: str | None = Field(default=None, max_length=64)


def _parse(value: str):  # noqa: ANN202
    try:
        return parse_repository_input(value)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/parse-repository")
def parse_repository(request: RepositoryInputRequest) -> dict[str, object]:
    parsed = _parse(request.repository)
    return {"full_name": parsed.full_name, "html_url": parsed.html_url}


@router.post("/onboard")
def onboard(request: RepositoryInputRequest, db: Session = Depends(get_db)) -> dict[str, object]:
    _parse(request.repository)
    result = create_rhd_onboarding_job(db, request.repository, request.run_sync) if settings.is_serverless else onboard_repository(db, request.repository, request.run_sync)
    repo = result["repository"]
    log_audit_event(db, "RHD_REPOSITORY_ONBOARDED", f"RHD onboarded repository {repo['full_name']} in {result['access_mode']} mode.", repository_id=int(repo["id"]), metadata={"access_mode": result["access_mode"], "run_sync": request.run_sync})
    db.commit()
    return result


@router.get("/repositories/{repository_id}/initial-scan")
def get_initial_scan(repo: Repository = Depends(require_repository), db: Session = Depends(get_db)) -> dict[str, object]:
    return initial_scan(db, repo.id)


@router.get("/repositories/{repository_id}/review")
def get_review(repo: Repository = Depends(require_repository), db: Session = Depends(get_db)) -> dict[str, object]:
    return full_repository_review(db, repo.id)


@router.post("/query")
def query(request: RHDQueryRequest, db: Session = Depends(get_db), client: str | None = Depends(client_id)) -> dict[str, object]:
    repository_or_404(db, request.repository_id)
    if not request.question.strip():
        raise HTTPException(status_code=422, detail="Enter a question")
    wanted = request.session_id or str((request.session_context or {}).get("session_id") or "")
    session = ensure_public_session(db, request.repository_id, wanted, client)
    context = session_context(session, request.session_context)
    record_message(db, session.id, request.repository_id, "user", request.question.strip())
    result = answer_question(db, request.repository_id, request.question, context)
    record_message(db, session.id, request.repository_id, "assistant", result["answer"], {"intent": result["intent"], "confidence": result["confidence"], "answer": _stored(result)})
    result["context"] = session_context(session, result.get("context"))
    log_audit_event(db, "RHD_QUERY_ANSWERED", f"RHD answered {result['intent']} query.", repository_id=request.repository_id, metadata={"intent": result["intent"]})
    db.commit()
    return result | {"session_id": session.id}


def _stored(result: dict[str, object]) -> dict[str, object]:
    """The answer as kept in the conversation. Repeated and derived parts are left out."""
    from fastapi.encoders import jsonable_encoder

    return jsonable_encoder({key: value for key, value in result.items() if key not in {"question", "evidence", "context", "repository"}})


@router.get("/intents")
def intents() -> dict[str, object]:
    examples = ["What does this repository do?", "Show me the architecture", "What should I fix first?", "Which issues are security-related?", "Is it ready for a release?", "What changed this week?", "What technical debt is there?"]
    return {"examples": [{"query": item, "intent": route_intent(item)} for item in examples]}
