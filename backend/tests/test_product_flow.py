"""The whole journey through the HTTP API, against the synthetic repository."""

import pytest

from app.db.models import AuditLogEvent, DeploymentJob
from app.evaluation.sample import FULL_NAME
from app.github.client import GitHubNetworkError, GitHubRateLimitError, GitHubRestService
from app.services import serverless_jobs


def analyze(api, repository=FULL_NAME):
    started = api.post("/api/v5/repositories/analyze", json={"repository": repository})
    assert started.status_code == 200, started.text
    job_id, seen = started.json()["job_id"], []
    for _ in range(40):
        job = api.get(f"/api/v5/jobs/{job_id}").json()
        seen.append(job["progress"])
        if job["status"] not in {"QUEUED", "RUNNING"}:
            return started.json(), job, seen
    raise AssertionError("the analysis did not finish")


def test_ten_step_flow(api, monkeypatch):
    # 1-2. Open the empty workspace and connect a repository.
    assert api.get("/api/v5/workspace").json()["repositories"] == []
    # 3-4. Analyze it and watch progress move forward.
    started, job, progress = analyze(api, f"https://github.com/{FULL_NAME}")
    repo_id = started["repository_id"]
    assert job["status"] == "COMPLETED", job["error"]
    assert progress == sorted(progress) and progress[-1] == 100 and len(set(progress)) > 5
    assert job["stage_results"]["evidence"]["checked"] > 0
    # 5. Findings.
    issues = {item["github_issue_number"]: item for item in api.get(f"/api/repositories/{repo_id}/issues").json()}
    assert len(issues) == 24
    assert issues[8]["escalation"] == "URGENT_REVIEW"
    # 6. Evidence with links into the repository.
    answer = api.post("/api/rhd/query", json={"repository_id": repo_id, "question": "What should I fix first?"}).json()
    cited = {number for item in answer["verified_facts"] + answer["interpretations"] for number in item["sources"]}
    assert cited and cited <= {source["id"] for source in answer["sources"]}
    assert all(source["source_url"].startswith(f"https://github.com/{FULL_NAME}") for source in answer["sources"])
    # 7. A follow-up that refers to the previous answer.
    first = api.post("/api/rhd/query", json={"repository_id": repo_id, "question": "Investigate issue #9", "session_id": answer["session_id"]}).json()
    follow = api.post("/api/rhd/query", json={"repository_id": repo_id, "question": "Who opened it?", "session_id": first["session_id"]}).json()
    assert follow["intent"] == "ISSUE_LOOKUP" and "#9" in follow["answer"]
    # 8. An investigation recommends an action and changes nothing by itself.
    writes = []
    monkeypatch.setattr(GitHubRestService, "add_issue_label", lambda self, name, number, label: writes.append(("label", number, label)) or {"id": 1})
    monkeypatch.setattr(GitHubRestService, "post_issue_comment", lambda self, name, number, body: writes.append(("comment", number, body)) or {"id": 2, "html_url": "https://github.com/x"})
    investigation = api.post(f"/api/issues/{issues[11]['id']}/investigate").json()
    pending = [item for item in api.get("/api/review-queue", params={"repository_id": repo_id}).json() if item["status"] == "PENDING"]
    assert investigation and pending and writes == []
    # 9. Reject it; this repository is not on the write allow-list, so approval cannot write either.
    rejected = api.post(f"/api/action-recommendations/{pending[0]['id']}/reject", json={"reason": "Not now"})
    assert rejected.status_code == 200, rejected.text
    assert writes == []
    # 10. The audit log has all of it and its chain is intact.
    events = {item["event_type"] for item in api.get("/api/audit-log", params={"limit": 100}).json()["items"]}
    assert {"ANALYSIS_COMPLETED", "RHD_QUERY_ANSWERED"} <= events and any("REJECT" in name for name in events)
    assert api.get("/api/audit-log/verify").json()["status"] == "INTACT"


def test_tampering_with_the_audit_log_is_detected(api):
    analyze(api)
    with api.factory() as db:
        event = db.query(AuditLogEvent).order_by(AuditLogEvent.id).first()
        event.safe_summary = "Nothing happened."
        db.commit()
    assert api.get("/api/audit-log/verify").json()["status"] == "ALTERED"


def test_connect_errors_are_specific(api):
    assert api.post("/api/v5/repositories/analyze", json={"repository": "not a repository"}).status_code == 422
    missing = api.post("/api/v5/repositories/analyze", json={"repository": "someone/missing"})
    assert missing.status_code == 404 and missing.json()["code"] and "private" in missing.json()["detail"]
    assert api.get("/api/repositories/999").status_code == 404
    assert api.get("/api/v5/jobs/unknown").status_code == 404


def test_a_second_analysis_joins_the_running_one(api):
    first = api.post("/api/v5/repositories/analyze", json={"repository": FULL_NAME}).json()
    second = api.post("/api/v5/repositories/analyze", json={"repository": FULL_NAME}).json()
    assert first["job_id"] == second["job_id"]


def failing_stage(monkeypatch, errors):
    stages = list(serverless_jobs.STAGES)
    name, label, key, work = stages[1]

    def flaky(db, repo, payload):
        if errors:
            raise errors.pop(0)
        return work(db, repo, payload)

    stages[1] = (name, label, key, flaky)
    monkeypatch.setattr(serverless_jobs, "STAGES", tuple(stages))


def test_a_lost_connection_is_retried_and_the_analysis_finishes(api, monkeypatch):
    failing_stage(monkeypatch, [GitHubNetworkError("offline"), GitHubNetworkError("offline")])
    assert analyze(api)[1]["status"] == "COMPLETED"


def test_a_rate_limit_stops_the_analysis_with_the_reason(api, monkeypatch):
    failing_stage(monkeypatch, [GitHubRateLimitError("GitHub rate limit reached.")])
    job = analyze(api)[1]
    assert job["status"] == "FAILED" and "rate limit" in job["error"]
    assert next(stage for stage in job["stages"] if stage["name"] == "SYNC_ISSUES")["status"] == "FAILED"
    notifications = api.get("/api/v5/notifications").json()["items"]
    assert [item["kind"] for item in notifications] == ["failed"]


def test_internal_errors_do_not_leak_details(api, monkeypatch):
    failing_stage(monkeypatch, [RuntimeError("password=hunter2")] * 9)
    job = analyze(api)[1]
    assert job["status"] == "FAILED" and "hunter2" not in job["error"]


def test_only_one_worker_can_hold_a_job(api):
    job_id = api.post("/api/v5/repositories/analyze", json={"repository": FULL_NAME}).json()["job_id"]
    with api.factory() as one, api.factory() as two:
        assert serverless_jobs._claim(one, job_id)
        assert not serverless_jobs._claim(two, job_id)


def test_the_background_worker_finishes_an_analysis(api):
    from app.services.job_runner import run_pending_analysis

    job_id = api.post("/api/v5/repositories/analyze", json={"repository": FULL_NAME}).json()["job_id"]
    for _ in range(30):
        if not run_pending_analysis():
            break
    with api.factory() as db:
        assert db.get(DeploymentJob, job_id).status == "COMPLETED"


def test_conversations_can_be_found_renamed_and_deleted(api):
    repo_id = analyze(api)[0]["repository_id"]
    session = api.post("/api/rhd/query", json={"repository_id": repo_id, "question": "Where is our technical debt?"}).json()["session_id"]
    found = api.get("/api/v5/conversations", params={"search": "technical debt"}).json()["conversations"]
    assert session in [row["id"] for row in found]
    assert api.get("/api/v5/conversations", params={"search": "zzz"}).json()["conversations"] == []
    assert api.patch(f"/api/v5/conversations/{session}", json={"title": "Debt review"}).status_code == 200
    detail = api.get(f"/api/v5/conversations/{session}").json()
    assert detail["title"] == "Debt review"
    reply = next(item for item in detail["messages"] if item["role"] == "assistant")
    assert reply["answer"]["sources"]
    assert api.delete(f"/api/v5/conversations/{session}").status_code == 204
    assert api.get(f"/api/v5/conversations/{session}").status_code == 404


def test_removing_a_repository_removes_all_of_its_data(api):
    repo_id = analyze(api)[0]["repository_id"]
    api.post("/api/rhd/query", json={"repository_id": repo_id, "question": "What should I fix first?"})
    assert api.delete(f"/api/repositories/{repo_id}").status_code == 200
    from app.db.session import Base

    with api.factory() as db:
        for table in Base.metadata.sorted_tables:
            if "repository_id" in table.c and table.name != "audit_log_events":
                assert db.execute(table.select().where(table.c.repository_id == repo_id)).first() is None, table.name


@pytest.mark.parametrize("path", ["readiness", "maintenance", "activity", "health", "brief/weekly", "pull-requests", "releases", "latest-analysis"])
def test_repository_reports_answer(api, path):
    repo_id = analyze(api)[0]["repository_id"]
    assert api.get(f"/api/repositories/{repo_id}/{path}").status_code == 200


def test_report_download_names_its_sources(api):
    repo_id = analyze(api)[0]["repository_id"]
    report = api.get(f"/api/repositories/{repo_id}/report.md")
    assert "attachment" in report.headers["content-disposition"]
    assert f"https://github.com/{FULL_NAME}/issues/" in report.text

