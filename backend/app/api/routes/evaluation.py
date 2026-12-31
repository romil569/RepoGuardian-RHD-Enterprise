from __future__ import annotations

from datetime import UTC, datetime
from threading import Lock

from fastapi import APIRouter

router = APIRouter(prefix="/api/evaluation", tags=["evaluation"])
_lock = Lock()
_latest: dict[str, object] = {}


@router.get("")
def latest_evaluation() -> dict[str, object]:
    """The last run in this process, if any. Results are never shipped with the code."""
    return _latest or {"status": "NOT_RUN"}


@router.post("/run")
def run_sample_evaluation() -> dict[str, object]:
    """Score the rules on the labelled synthetic sample. Uses its own in-memory database and no network."""
    from app.evaluation.runner import run_evaluation

    with _lock:
        result = run_evaluation() | {"status": "OK", "ran_at": datetime.now(UTC)}
        _latest.clear()
        _latest.update(result)
    return result
