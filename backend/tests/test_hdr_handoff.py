"""RHD's side of HDR: the mode, the handoff file, and the result that comes back."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.core.config import settings
from app.db.models import DeploymentJob, HdrPreference, Issue, Repository
from app.services import hdr_handoff, serverless_jobs
from app.services.hdr_handoff import checksum
from test_product_flow import analyze

SKILL = Path(__file__).resolve().parents[2] / "hdr-skill"


@pytest.fixture(autouse=True)
def work_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "hdr_work_dir", str(tmp_path / "hdr work"))
    return tmp_path / "hdr work"


def files(work_dir: Path) -> list[Path]:
    return sorted(work_dir.rglob("handoff.json"))


def test_report_only_is_the_default_and_never_starts_hdr(api, work_dir, monkeypatch):
    monkeypatch.setattr(hdr_handoff, "create_handoff", lambda *a, **k: pytest.fail("HDR was started"))
    started, job, _ = analyze(api)
    assert job["status"] == "COMPLETED" and not work_dir.exists()
    view = api.get(f"/api/repositories/{started['repository_id']}/hdr").json()
    assert view["mode"] == "REPORT_ONLY" and view["handoff"] is None and view["command"] is None and view["findings"] == []
    with api.factory() as db:
        assert db.query(HdrPreference).count() == 0


def test_report_and_fix_passes_the_findings(api, work_dir):
    started, _, _ = analyze(api)
    base = f"/api/repositories/{started['repository_id']}"
    assert api.patch(f"{base}/hdr/mode", json={"mode": "REPORT_AND_FIX"}).json()["mode"] == "REPORT_AND_FIX"
    assert files(work_dir) == []  # choosing the mode alone sends nothing
    analyze(api)
    (path,) = files(work_dir)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["schema"] == "repoguardian-handoff/1" and data["checksum"] == checksum(data)
    open_issues = {item["github_issue_number"]: item for item in api.get(f"{base}/issues", params={"state": "OPEN"}).json()}
    sent = {item["number"]: item for item in data["findings"] if item["number"]}
    assert sent.keys() == open_issues.keys()
    for number, item in sent.items():
        assert (item["type"], item["priority"]) == (open_issues[number]["classification"], open_issues[number]["priority"])
        assert item["evidence"][0]["url"] == open_issues[number]["html_url"] and 0 <= item["confidence"] <= 1
    with api.factory() as db:
        assert data["commit"] == db.get(Repository, started["repository_id"]).profile["head_sha"]
    assert any(7 in pull["mentions_issues"] for pull in data["open_pull_requests"])
    # Back to report only: the next analysis sends nothing.
    api.patch(f"{base}/hdr/mode", json={"mode": "REPORT_ONLY"})
    analyze(api)
    assert files(work_dir) == [path]


def test_send_to_hdr_uses_the_finished_report(api, work_dir):
    started, _, _ = analyze(api)
    with api.factory() as db:
        jobs = db.query(DeploymentJob).count()
    view = api.post(f"/api/repositories/{started['repository_id']}/hdr/handoff")
    assert view.status_code == 200, view.text
    view = view.json()
    with api.factory() as db:
        assert db.query(DeploymentJob).count() == jobs
    assert view["mode"] == "REPORT_ONLY" and view["findings"] and {item["status"] for item in view["findings"]} == {"SENT"}
    path = files(work_dir)[0].resolve().as_posix()
    assert view["command"].startswith(f'claude "/hdr:fix {path}" --plugin-dir "') and "hdr-skill" in view["command"]
    events = {item["event_type"] for item in api.get("/api/audit-log", params={"limit": 100}).json()["items"]}
    assert "HDR_HANDOFF_CREATED" in events


def test_of_two_reports_sent_in_one_second_the_later_one_counts(work_dir):
    for name, age in (("20260101T120000Z-ffffffff", 5), ("20260101T120000Z-00000000", 0), ("20260101T115959Z-eeeeeeee", 0)):
        folder = hdr_handoff._root(1) / name
        folder.mkdir(parents=True)
        (folder / "handoff.json").write_text("{}", encoding="utf-8")
        os.utime(folder / "handoff.json", (1_800_000_000 - age,) * 2)
    assert hdr_handoff._latest(1).name == "20260101T120000Z-00000000"


def test_sending_needs_a_finished_report(api):
    started = api.post("/api/v5/repositories/analyze", json={"repository": "repoguardian-sample/parcel-tracker"}).json()
    assert api.post(f"/api/repositories/{started['repository_id']}/hdr/handoff").status_code == 409


def test_a_failing_hdr_never_harms_the_report(api, monkeypatch):
    started, _, _ = analyze(api)
    base = f"/api/repositories/{started['repository_id']}"
    api.patch(f"{base}/hdr/mode", json={"mode": "REPORT_AND_FIX"})
    monkeypatch.setattr(hdr_handoff, "build_handoff", lambda *a: 1 / 0)
    _, job, _ = analyze(api)
    assert job["status"] == "COMPLETED" and job["error"] is None
    assert api.get(f"{base}/report.md").status_code == 200
    events = {item["event_type"] for item in api.get("/api/audit-log", params={"limit": 100}).json()["items"]}
    assert "HDR_HANDOFF_FAILED" in events


def test_a_failed_analysis_sends_nothing(api, work_dir, monkeypatch):
    started, _, _ = analyze(api)
    api.patch(f"/api/repositories/{started['repository_id']}/hdr/mode", json={"mode": "REPORT_AND_FIX"})
    broken = [(*stage[:3], lambda *a: 1 / 0) if stage[0] == "ANALYZE" else stage for stage in serverless_jobs.STAGES]
    monkeypatch.setattr(serverless_jobs, "STAGES", tuple(broken))
    _, job, _ = analyze(api)
    assert job["status"] == "FAILED" and files(work_dir) == []


def test_security_text_and_credentials_stay_out(api, work_dir):
    started, _, _ = analyze(api)
    secret = "ghp_" + "b" * 36
    with api.factory() as db:
        plain = db.query(Issue).filter_by(repository_id=started["repository_id"], github_issue_number=1).one()
        plain.body = f"{plain.body}\nmy login {secret}"
        db.commit()
    api.post(f"/api/repositories/{started['repository_id']}/hdr/handoff")
    text = files(work_dir)[0].read_text(encoding="utf-8")
    assert secret not in text
    hidden = [item for item in json.loads(text)["findings"] if item["security"]]
    assert hidden and all(item["untrusted_text"] == hdr_handoff.WITHHELD for item in hidden)


@pytest.fixture()
def sent(api, work_dir):
    started, _, _ = analyze(api)
    url = f"/api/repositories/{started['repository_id']}/hdr"
    api.post(f"{url}/handoff")
    path = files(work_dir)[0]
    return url, path, json.loads(path.read_text(encoding="utf-8"))


def result_for(handoff: dict, **row: object) -> dict:
    return {"schema": "repoguardian-hdr-result/1", "handoff_id": handoff["handoff_id"], "handoff_checksum": handoff["checksum"], "stage": "DONE", "findings": [{"id": handoff["findings"][0]["id"], "source": "RHD", "category": "FIXABLE", "reason": "Cause found", "status": "PLANNED", **row}]}


PROOF = {"command": "pytest x", "before_exit": 1, "after_exit": 0, "suite_after_exit": 0}


@pytest.mark.parametrize(("row", "status"), [
    ({"status": "FIXED", "commit": "a" * 40, "test": PROOF}, "FIXED"),
    ({"status": "FIXED", "commit": "a" * 40}, "NOT_PROVEN"),
    ({"status": "FIXED", "test": PROOF}, "NOT_PROVEN"),
    ({"status": "FIXED", "commit": "a" * 40, "test": PROOF | {"before_exit": 0}}, "NOT_PROVEN"),
    ({"status": "DOCS_FIXED", "commit": "a" * 40, "diff": "+x"}, "DOCS_FIXED"),
    ({"status": "DOCS_FIXED", "commit": "a" * 40}, "NOT_PROVEN"),
])
def test_fixed_is_shown_only_with_proof(api, sent, row, status):
    url, path, handoff = sent
    path.with_name("hdr-result.json").write_text(json.dumps(result_for(handoff, **row)), encoding="utf-8")
    view = api.get(url).json()
    assert view["problem"] is None and view["findings"][0]["status"] == status


@pytest.mark.parametrize(("content", "message"), [
    ("{broken", "damaged"),
    (json.dumps({"schema": "repoguardian-hdr-result/0"}), "uses format"),
    (json.dumps({"schema": "repoguardian-hdr-result/1", "handoff_id": "other"}), "another handoff"),
])
def test_bad_result_file_gives_a_clear_error(api, sent, content, message):
    url, path, _ = sent
    path.with_name("hdr-result.json").write_text(content, encoding="utf-8")
    view = api.get(url)
    assert view.status_code == 200 and message in view.json()["problem"]
    assert api.get(url.removesuffix("/hdr") + "/report.md").status_code == 200


def test_damaged_handoff_gives_a_clear_error(api, sent):
    url, path, handoff = sent
    path.write_text(json.dumps(handoff | {"commit": "0" * 40}), encoding="utf-8")
    view = api.get(url).json()
    assert "changed or damaged" in view["problem"] and "Send to HDR" in view["problem"] and view["command"] is None


def test_the_skill_reads_what_the_app_writes(sent):
    """The two sides share no code, so this keeps their file format the same."""
    _, path, handoff = sent
    code = f"import sys; sys.path.insert(0, {str(SKILL / 'scripts')!r}); import hdr; from pathlib import Path; print(len(hdr.load_handoff(Path({str(path)!r}))['findings']))"
    done = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, check=True)
    assert int(done.stdout) == len(handoff["findings"])


def test_removing_the_repository_removes_its_files(api, sent):
    url, path, _ = sent
    assert api.delete(url.removesuffix("/hdr")).status_code == 200
    assert not path.exists()


def test_public_mode_has_no_hdr(api, sent, monkeypatch):
    url, _, _ = sent
    monkeypatch.setattr(settings, "public_analysis_mode", True)
    assert api.post(f"{url}/handoff").status_code == 403
    assert api.patch(f"{url}/mode", json={"mode": "REPORT_AND_FIX"}).status_code == 403
    view = api.get(url).json()
    assert view["available"] is False and view["findings"] == []


def test_containers_without_the_skill_have_no_hdr(api, sent, monkeypatch, tmp_path):
    url, _, _ = sent
    monkeypatch.setattr(hdr_handoff, "PROJECT", tmp_path)
    assert api.get(url).json()["available"] is False
    assert api.post(f"{url}/handoff").status_code < 500
