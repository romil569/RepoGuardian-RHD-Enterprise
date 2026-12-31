"""Attempts to get around the access, approval and privacy rules."""

import re
import threading
from datetime import UTC, datetime

import pytest

from app.core.config import Settings, settings
from app.db.models import ActionRecommendation, Issue, Repository
from app.db.session import Base
from app.evaluation.sample import FULL_NAME, SampleApi, SampleGitHub
from app.github.client import GitHubNotFoundError, GitHubRestService
from app.services import github_sync
from app.services.action_recommendations import ActionWorkflowError, approve_recommendation, execute_recommendation

EVIL = {"Origin": "https://evil.example"}


@pytest.fixture()
def analyzed(api):
    repo_id = api.post("/api/repositories/connect", json={"repository": FULL_NAME}).json()["repository"]["id"]
    api.post(f"/api/repositories/{repo_id}/sync")
    issue = api.get(f"/api/repositories/{repo_id}/issues").json()[0]
    return repo_id, issue["id"]


@pytest.mark.parametrize("origin", ["https://evil.example", "null", "http://localhost:3000.evil.example", "http://evil.example:3000"])
def test_another_website_cannot_trigger_anything(api, analyzed, origin):
    """A web page can send simple POST requests to localhost without reading the reply."""
    repo_id, issue_id = analyzed
    for path in (f"/api/issues/{issue_id}/investigate", f"/api/repositories/{repo_id}/sync", "/api/action-recommendations/1/approve", "/api/evaluation/run"):
        response = api.post(path, headers={"Origin": origin, "Content-Type": "text/plain"}, content=b'{"actor":"x"}')
        assert response.status_code == 403, path
    assert api.get("/api/review-queue").json() == []


def test_the_own_interface_and_tools_without_a_browser_still_work(api, analyzed):
    _, issue_id = analyzed
    assert api.post(f"/api/issues/{issue_id}/investigate", headers={"Origin": "http://localhost:3000"}).status_code == 200
    assert api.post(f"/api/issues/{issue_id}/investigate").status_code == 200


def test_private_data_from_before_public_mode_stays_hidden(api, analyzed, monkeypatch):
    repo_id, issue_id = analyzed
    api.post(f"/api/issues/{issue_id}/investigate")
    analysis = api.post("/api/v5/repositories/analyze", json={"repository": FULL_NAME}).json()
    db = api.factory()
    db.query(Repository).update({"is_private": True})
    db.commit()
    monkeypatch.setattr(settings, "public_analysis_mode", True)
    monkeypatch.setattr(settings, "rate_limit_max_requests", 10_000)
    monkeypatch.setattr(settings, "rate_limit_expensive_max_requests", 10_000)
    job = analysis.get("job_id")
    paths = [
        "/api/repositories", f"/api/repositories/{repo_id}", f"/api/repositories/{repo_id}/issues", f"/api/repositories/{repo_id}/report.md", f"/api/repositories/{repo_id}/activity",
        f"/api/issues/{issue_id}", f"/api/issues/{issue_id}/history", "/api/review-queue", "/api/action-recommendations/1", "/api/audit-log", "/api/v5/workspace", "/api/v5/notifications",
        f"/api/v5/repositories/{repo_id}/architecture", f"/api/v4/graph/neural-map/{repo_id}", f"/api/v4/pr/{repo_id}/23/risk", "/api/v4/mission-control", "/api/v4/observatory", "/api/investigations/1/feedback",
        f"/api/rhd/repositories/{repo_id}/review", f"/api/analytics/health?repository_id={repo_id}", f"/api/analytics/brief/weekly?repository_id={repo_id}", f"/api/jobs/{job}", f"/api/v5/jobs/{job}",
    ]
    names = ("parcel", "repoguardian-sample")
    leaks = [path for path in paths if any(name in api.get(path).text.lower() for name in names)]
    posts = {
        "/api/rhd/query": {"repository_id": repo_id, "question": "What does this project do?"},
        "/api/platform/rag/query": {"repository_id": repo_id, "query": "carrier"},
        "/api/v4/rag/pipeline": {"repository_id": repo_id, "query": "carrier"},
        "/api/v4/incidents/investigate": {"repository_id": repo_id, "query": "carrier"},
        "/api/v4/agent-mesh/run": {"repository_id": repo_id, "objective": "carrier"},
        f"/api/repositories/{repo_id}/search": {"query": "carrier"},
        f"/api/issues/{issue_id}/investigate": {},
    }
    leaks += [path for path, body in posts.items() if api.post(path, json=body).status_code != 404]
    assert leaks == []


def test_a_body_without_a_declared_size_is_limited(api):
    def chunks():
        for _ in range(30):
            yield b"x" * 100_000

    assert api.post("/api/rhd/query", content=chunks(), headers={"Content-Type": "application/json"}).status_code == 413


def test_a_webhook_without_a_declared_size_is_limited(api, monkeypatch):
    monkeypatch.setattr(settings, "github_webhook_secret", "s" * 32)

    def chunks():
        for _ in range(60):
            yield b"x" * 100_000

    assert api.post("/api/github/webhooks", content=chunks()).status_code == 413


def test_local_file_scanning_is_off_in_public_mode(api, analyzed, monkeypatch):
    monkeypatch.setattr(settings, "public_analysis_mode", True)
    assert api.post("/api/platform/code/analyze", json={"repository_id": analyzed[0], "local_path": "."}).status_code == 403


def test_public_writes_need_an_access_token():
    with pytest.raises(ValueError, match="API_ACCESS_TOKEN"):
        Settings(_env_file=None, public_analysis_mode=True, enable_public_write_actions=True).validate_policy()


def test_two_people_pressing_execute_at_once_send_one_comment(tmp_path, monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.agents.workflows.investigation import InvestigationOrchestrator

    engine = create_engine(f"sqlite:///{tmp_path}/race.db", connect_args={"check_same_thread": False, "timeout": 10})
    Base.metadata.create_all(engine)
    make = sessionmaker(bind=engine)
    db = make()
    repo, _ = github_sync.connect_repository(db, FULL_NAME, SampleGitHub())
    github_sync.sync_repository(db, repo.id, SampleGitHub())
    issue = db.query(Issue).filter_by(github_issue_number=11).one()
    InvestigationOrchestrator(db).investigate_issue(issue.id)
    row = db.query(ActionRecommendation).one()
    approve_recommendation(db, row)
    db.commit()
    monkeypatch.setattr(settings, "github_write_mode", "enabled")
    monkeypatch.setattr(settings, "allowed_write_repository", FULL_NAME)
    writes, ready = [], threading.Barrier(2)

    class Slow:
        def get_label(self, *args):
            return {}

        def get_issue_comments(self, *args):
            return []

        def add_issue_label(self, *args):
            writes.append(args)
            threading.Event().wait(0.3)
            return {}

        post_issue_comment = add_issue_label

    def press():
        session = make()
        item = session.get(ActionRecommendation, row.id)
        assert item.status == "APPROVED"
        ready.wait()
        try:
            execute_recommendation(session, item, Slow())
            session.commit()
        except ActionWorkflowError:
            pass
        session.close()

    threads = [threading.Thread(target=press) for _ in range(2)]
    [item.start() for item in threads]
    [item.join() for item in threads]
    assert len(writes) == 1
    db.expire_all()
    assert row.status == "EXECUTED"
    engine.dispose()


def test_a_repository_that_became_private_disappears_from_the_public_site(api, analyzed, monkeypatch):
    monkeypatch.setattr(settings, "public_analysis_mode", True)

    class Gone(GitHubRestService):
        def get_repository(self, name):
            raise GitHubNotFoundError("Repository not found")

    monkeypatch.setattr(github_sync, "github_service", Gone)
    api.post(f"/api/repositories/{analyzed[0]}/sync")
    assert api.get("/api/repositories").json() == []


def test_a_credential_in_an_issue_is_flagged_but_not_copied(api, monkeypatch):
    token = "ghp_" + "A1b2C3d4E5" * 4
    original = SampleApi.issues

    def with_token(self, *args, **kwargs):
        rows = original(self, *args, **kwargs)
        for row in rows:
            if row["number"] == 1:
                row["body"] = f"Tracking fails. My key is {token} if that helps."
        return rows

    monkeypatch.setattr(SampleApi, "issues", with_token)
    repo_id = api.post("/api/repositories/connect", json={"repository": FULL_NAME}).json()["repository"]["id"]
    api.post(f"/api/repositories/{repo_id}/sync")
    row = next(item for item in api.get(f"/api/repositories/{repo_id}/issues").json() if item["github_issue_number"] == 1)
    investigation = api.post(f"/api/issues/{row['id']}/investigate")
    asked = api.post("/api/rhd/query", json={"repository_id": repo_id, "question": f"What is {token}?"}).json()
    seen = [str(row), investigation.text, api.get(f"/api/v5/conversations/{asked['session_id']}").text, api.get(f"/api/repositories/{repo_id}/report.md").text, api.get("/api/audit-log").text]
    assert not any(token in text for text in seen)
    assert row["escalation"] == "URGENT_REVIEW" or "SECURITY" in str(row).upper()
    assert "CREDENTIAL_IN_TEXT" in investigation.text


def test_a_hostile_title_stays_text_in_the_report(api, analyzed):
    db = api.factory()
    for issue in db.query(Issue).filter_by(state="OPEN"):
        issue.title = "Crash](https://evil.example) <img src=x onerror=alert(1)> ![x](https://evil.example/p.png)"
        issue.last_synced_at = datetime.now(UTC)  # as a new sync does, so that the triage is made again
    db.commit()
    report = api.get(f"/api/repositories/{analyzed[0]}/report.md").text
    assert "evil.example" in report
    assert "<img" not in report and not re.search(r"(?<!\\)\]\(https://evil", report)


def test_refreshing_keeps_the_code_index_and_repeated_webhooks_share_one_job(api, monkeypatch):
    from app.db.models import IndexedDocument

    monkeypatch.setattr(settings, "allow_unsigned_webhooks", True)
    job = api.post("/api/v5/repositories/analyze", json={"repository": FULL_NAME}).json()
    for _ in range(60):
        if api.get(f"/api/v5/jobs/{job['job_id']}").json()["status"] == "COMPLETED":
            break
    files = lambda: api.factory().query(IndexedDocument).filter(IndexedDocument.file_path.isnot(None)).count()  # noqa: E731
    before = files()
    api.post(f"/api/repositories/{job['repository_id']}/sync")
    assert before and files() == before
    jobs = {api.post("/api/github/webhooks", json={"repository": {"full_name": FULL_NAME}}, headers={"X-GitHub-Event": "issues"}).json()["queued_job_id"] for _ in range(5)}
    assert len(jobs) == 1
