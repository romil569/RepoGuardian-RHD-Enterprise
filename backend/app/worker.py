"""Standalone background worker: `python -m app.worker`. Needs the same DATABASE_URL as the API."""

from __future__ import annotations

import logging
import signal

from app.core.config import settings
from app.db.session import initialize_database
from app.services.job_runner import runner


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    if settings.enable_startup_schema_create:
        initialize_database()
    signal.signal(signal.SIGTERM, lambda *_: runner._stop.set())
    logging.getLogger("app.worker").info("worker started, queue backend: %s", settings.queue_backend)
    try:
        runner.run_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
