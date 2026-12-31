"""Processes queued work: repository analyses and webhook refreshes.

Runs as a thread inside the API for local installs, or on its own with
`python -m app.worker`. Serverless hosting has neither, so there an analysis moves
forward each time its status is requested.
"""

from __future__ import annotations

import logging
import threading

from sqlalchemy import or_

from app.db.models import DeploymentJob
from app.db.session import SessionLocal
from app.platform.queue import Job, JobType
from app.platform.runtime import job_queue
from app.services.github_sync import RepositorySync, repository_sync_lock
from app.services.serverless_jobs import ACTIVE, ANALYSIS_JOB, advance_rhd_job
from app.services.source_analysis import analyze_repository_source

logger = logging.getLogger(__name__)
IDLE_SECONDS = 2.0


def refresh_after_webhook(job: Job) -> None:
    """Fetch only what changed since the last sync. The webhook body itself is not trusted as data."""
    if job.repository_id is None:
        return
    db = SessionLocal()
    try:
        with repository_sync_lock(job.repository_id):
            sync = RepositorySync(db, job.repository_id)
            sync.issues()
            sync.pull_requests()
            if job.job_type is JobType.RELEASE_ANALYSIS:
                sync.releases()
            if job.job_type is JobType.CODE_INDEX:
                sync.commits()
                analyze_repository_source(db, job.repository_id, sync.github)
            sync.complete()
    finally:
        db.close()


HANDLERS = dict.fromkeys((JobType.ISSUE_INVESTIGATION, JobType.PR_RISK_ANALYSIS, JobType.CODE_INDEX, JobType.RELEASE_ANALYSIS, JobType.REPOSITORY_SYNC), refresh_after_webhook)


def run_pending_analysis() -> bool:
    """Advance the oldest waiting analysis by one stage."""
    from datetime import UTC, datetime

    db = SessionLocal()
    try:
        job_id = (
            db.query(DeploymentJob.id)
            .filter(DeploymentJob.job_type == ANALYSIS_JOB, DeploymentJob.status.in_(ACTIVE), or_(DeploymentJob.lease_until.is_(None), DeploymentJob.lease_until < datetime.now(UTC)))
            .order_by(DeploymentJob.created_at)
            .limit(1)
            .scalar()
        )
        if job_id is None:
            return False
        before = db.get(DeploymentJob, job_id).stage
        after = advance_rhd_job(db, job_id)
        # A stage that failed and will be retried waits for the next idle period.
        return after["stage"] != before or after["status"] not in ACTIVE
    finally:
        db.close()


class JobRunner:
    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._wake = threading.Event()

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.running:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self.run_forever, name="repoguardian-jobs", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread:
            self._thread.join(timeout=5)
        self._thread = None

    def wake(self) -> None:
        self._wake.set()

    def run_forever(self) -> None:
        while not self._stop.is_set():
            worked = False
            for task in (run_pending_analysis, lambda: job_queue.run_next(HANDLERS) is not None):
                try:
                    worked = task() or worked
                except Exception:
                    logger.exception("background job failed")
            if not worked:
                self._wake.wait(IDLE_SECONDS)
                self._wake.clear()


runner = JobRunner()
