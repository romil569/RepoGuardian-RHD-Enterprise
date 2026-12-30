"""The real API on a throwaway database, with the synthetic repository in place of GitHub.

Used by the browser tests: python tests/e2e_server.py [port]
Approved writes are recorded in memory. Nothing can reach GitHub from here.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

work = tempfile.mkdtemp(prefix="repoguardian-e2e-")
os.environ |= {
    "DATABASE_URL": f"sqlite:///{Path(work, 'e2e.db').as_posix()}", "APP_ENV": "test", "GITHUB_AUTH_MODE": "token", "GITHUB_TOKEN": "", "GITHUB_WRITE_MODE": "enabled",
    "ALLOWED_WRITE_REPOSITORY": "repoguardian-sample/parcel-tracker", "DEMO_GITHUB_REPOSITORY": "repoguardian-sample/parcel-tracker", "AI_PROVIDER_MODE": "deterministic", "DATA_BACKEND": "sqlite", "QUEUE_BACKEND": "local", "HDR_WORK_DIR": str(Path(work, "hdr-work")), "FRONTEND_URL": "http://127.0.0.1:3100",
}
os.chdir(work)  # so that no .env file is picked up
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import uvicorn  # noqa: E402

from app.evaluation.sample import FULL_NAME, SampleGitHub  # noqa: E402
from app.github import client  # noqa: E402
from app.main import app  # noqa: E402
from app.services import github_sync, source_analysis  # noqa: E402

written: list[dict[str, object]] = []


class RecordingGitHub(SampleGitHub):
    def add_issue_label(self, full_name, number, label):  # noqa: ANN001, ANN201
        written.append({"action": "label", "number": number, "value": label})
        return {"id": len(written)}

    def post_issue_comment(self, full_name, number, body):  # noqa: ANN001, ANN201
        written.append({"action": "comment", "number": number, "value": body})
        return {"id": len(written), "html_url": f"https://github.com/{FULL_NAME}/issues/{number}#issuecomment-{len(written)}"}


service = RecordingGitHub()
for module in (client, github_sync, source_analysis):
    module.github_service = lambda: service
sys.modules["app.services.action_recommendations"].__dict__.update({name: (lambda: service) for name in ("github_service", "GitHubCliService") if name in sys.modules["app.services.action_recommendations"].__dict__})


@app.get("/e2e/writes")
def writes() -> list[dict[str, object]]:
    return written


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]) if len(sys.argv) > 1 else 8010, log_level="warning")
