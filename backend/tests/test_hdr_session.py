"""HDR steered from the app: a real clone, real tests and commits, a scripted model. And attempts to get around it."""

from __future__ import annotations

import shutil
import time
from pathlib import Path

import pytest

import hdr_fakes
from app.core.config import settings
from app.db.models import AuditLogEvent
from app.evaluation.sample import FULL_NAME
from app.services import hdr_session, hdr_setup
from app.services.hdr_engine import Lost
from hdr_fakes import KINDS, ScriptedModel, git, make_clone
from test_product_flow import analyze


@pytest.fixture
def desk(api, tmp_path, monkeypatch):
    """The app with a finished report, a clone, and Ollama that answers."""
    monkeypatch.setattr(settings, "hdr_work_dir", str(tmp_path / "hdr work"))
    monkeypatch.setattr(hdr_setup, "ollama_version", lambda: "0.40.0")
    monkeypatch.setattr(hdr_setup, "find_clones", lambda name, seconds=2.0: [])
    clone = make_clone(tmp_path / "my clone", FULL_NAME)
    started, _, _ = analyze(api)
    box = Desk(api, started["repository_id"], clone, monkeypatch)
    yield box
    hdr_session.close_session()


class Desk:
    def __init__(self, api, repository_id, clone, monkeypatch) -> None:
        self.api, self.base, self.clone, self.patch = api, f"/api/repositories/{repository_id}/hdr", clone, monkeypatch
        self.model = ScriptedModel()
        monkeypatch.setattr(hdr_session, "make_model", lambda name: self.model)

    def connect(self, wait: str | None = "choose", **options):
        view = self.api.post(f"{self.base}/session", json={"clone": str(self.clone), "model": "qwen3.5:9b", "speed": "careful"} | options)
        assert view.status_code == 200, view.text
        return self.until(wait) if wait else view.json()

    def until(self, *phases: str, lost: bool = False):
        for _ in range(1200):
            view = self.api.get(f"{self.base}/session").json()
            if view["lost"] and not lost:
                raise AssertionError(view["lost"])
            if view["phase"] in phases and (not lost or view["lost"]):
                return view
            time.sleep(0.05)
        raise AssertionError(f"still {view['phase']}: {view['log'][-3:]}")

    def do(self, action: str, body=None, status: int = 200):
        response = self.api.post(f"{self.base}/session/{action}", json=body)
        assert response.status_code == status, response.text
        return response.json()

    def approve(self, *ids: str, tests: bool = True):
        self.do("approve", {"ids": list(ids), "run_tests": tests})
        return self.until("commit", "gaveup", "stopped")

    def commit(self, view, *phases: str):
        item = finding(view, view["chosen"][view["at"]])
        self.do("commit", {"id": item["id"], "print": item["print"]})
        return self.until(*phases)

    def untouched(self) -> bool:
        return not git(self.clone, "status", "--porcelain") and git(self.clone, "rev-parse", "--abbrev-ref", "HEAD").strip() == "main"

    def branches(self) -> list[str]:
        return [line.strip("* ").strip() for line in git(self.clone, "branch", "--list").splitlines()]


def finding(view, name):
    return next(item for item in view["findings"] if item["id"] == name)


def test_the_whole_run_waits_for_the_person_at_each_step(desk) -> None:
    assert desk.api.get(f"{desk.base}/session").json() is None
    view = desk.connect()
    assert [row["state"] for row in view["checks"]] == ["ok"] * 3
    assert {item["id"] for item in view["findings"] if item["category"] == "FIXABLE"} == set(KINDS)
    assert sum(view["commits_per_day"]) == 30 and len(view["commits_per_day"]) == 84 and view["commits_per_day"][-1] == 1
    assert desk.untouched() and desk.branches() == ["main"]

    view = desk.approve("ISSUE-18", "ISSUE-21")
    item = finding(view, "ISSUE-18")
    assert view["phase"] == "commit" and view["stage"] == 3
    assert "+    return x, y" in item["diff"] and "test_issue_18" in item["whole"] and item["proven"]["before_exit"] == 1 and item["proven"]["suite_after_exit"] == 0
    assert "assert" in item["failure"] and "test_a_place" in item["test"]
    assert git(desk.clone, "log", "--all", "--oneline").count("\n") == 30  # nothing is committed yet

    view = desk.commit(view, "commit")  # the next one is the document
    assert finding(view, "ISSUE-18")["status"] == "FIXED" and view["chosen"][view["at"]] == "ISSUE-21" and view["stage"] == 2
    view = desk.commit(view, "report")
    assert finding(view, "ISSUE-21")["status"] == "DOCS_FIXED" and desk.untouched()
    assert desk.branches() == ["hdr/issue-18", "hdr/issue-21", "main"]
    report = desk.api.get(f"{desk.base}/report.md").text
    assert "Draft pull request" in report and "Nothing was pushed" in report

    # Undo and redo give back exactly the same commit.
    commit = finding(view, "ISSUE-21")["commit"]
    view = desk.do("undo")
    assert view["phase"] == "undone" and finding(view, "ISSUE-21")["status"] == "UNDONE" and "hdr/issue-21" not in desk.branches()
    assert (Path(view["folder"]) / "undone-issue-21.patch").read_text().startswith("diff --git")
    view = desk.do("redo")
    assert view["phase"] == "report" and git(desk.clone, "rev-parse", "hdr/issue-21").strip() == commit and desk.untouched()
    overview = desk.api.get(desk.base).json()
    assert {item["id"]: item["status"] for item in overview["findings"] if item["id"] in KINDS} == {"ISSUE-18": "FIXED", "ISSUE-21": "DOCS_FIXED", "ISSUE-24": "PLANNED"}
    with desk.api.factory() as db:
        kinds = [row.event_type for row in db.query(AuditLogEvent).filter(AuditLogEvent.event_type.like("HDR_%"))]
    assert kinds.count("HDR_COMMIT_APPROVED") == 2 and "HDR_FIXES_APPROVED" in kinds and "HDR_COMMIT_UNDONE" in kinds


def test_nothing_starts_without_a_connection(desk) -> None:
    for action, body in (("approve", {"ids": ["ISSUE-18"], "run_tests": True}), ("commit", {"id": "ISSUE-18", "print": "0" * 64}), ("stop", None), ("undo", None), ("next", None)):
        assert "not connected" in desk.do(action, body, 409)["detail"]
    assert desk.untouched()


def test_disconnecting_at_the_plan_changes_no_file(desk) -> None:
    before = {path: path.read_bytes() for path in desk.clone.rglob("*") if path.is_file() and ".git" not in path.parts}
    desk.connect()
    assert desk.api.delete(f"{desk.base}/session").json() == {"connected": False}
    assert desk.api.get(f"{desk.base}/session").json() is None
    assert before == {path: path.read_bytes() for path in desk.clone.rglob("*") if path.is_file() and ".git" not in path.parts}
    assert desk.untouched() and desk.branches() == ["main"]


@pytest.mark.parametrize(("change", "reason", "states"), [
    ({"ollama": None}, "Ollama is not running", ["failed", "skipped", "skipped"]),
    ({"clone": ""}, "needs a copy", ["ok", "failed", "skipped"]),
    ({"clone": "elsewhere"}, "not a clone of", ["ok", "failed", "skipped"]),
    ({"dirty": True}, "uncommitted", ["ok", "failed", "skipped"]),
    ({"model": Lost("The connection to Ollama was lost.")}, "did not answer in time", ["ok", "ok", "failed"]),
])
def test_a_failed_connection_says_why_and_never_opens(desk, tmp_path, change, reason, states) -> None:
    if "ollama" in change:
        desk.patch.setattr(hdr_setup, "ollama_version", lambda: None)
    if change.get("dirty"):
        (desk.clone / "README.md").write_text("my own work")
    if "model" in change:
        def ask(*_: object) -> None:
            raise change["model"]
        desk.model.ask = ask
    (tmp_path / "elsewhere").mkdir()
    folder = {"elsewhere": str(tmp_path / "elsewhere"), "": ""}.get(change.get("clone", "same"), str(desk.clone))
    view = desk.connect("refused", clone=folder)
    assert reason in view["problem"]["reason"] and view["problem"]["next"] and [row["state"] for row in view["checks"]] == states
    if change.get("dirty"):
        assert (desk.clone / "README.md").read_text() == "my own work"
    if change.get("clone") == "elsewhere":  # a wrong folder is not offered as a copy the next time
        setup = desk.api.get(f"{desk.base}/setup").json()
        assert folder not in setup["clones"] and "clone" not in setup["choice"] and setup["choice"]["model"]
    # The next try is a new one.
    if "ollama" in change:
        desk.patch.setattr(hdr_setup, "ollama_version", lambda: "0.40.0")
        assert desk.connect()["phase"] == "choose"


def test_only_the_change_that_was_shown_can_be_committed(desk) -> None:
    desk.connect()
    view = desk.approve("ISSUE-18")
    assert view["phase"] == "commit", [finding(view, "ISSUE-18"), view["log"][-6:]]
    for body in ({"id": "ISSUE-18", "print": "0" * 64}, {"id": "ISSUE-24", "print": finding(view, "ISSUE-18")["print"]}):
        assert "not the change that waits" in desk.do("commit", body, 409)["detail"]
    (desk.clone / "tracker/map.py").write_text("import os\n")  # changed behind the person's back
    detail = desk.do("commit", {"id": "ISSUE-18", "print": finding(view, "ISSUE-18")["print"]}, 409)["detail"]
    assert "not the one that was approved" in detail and git(desk.clone, "log", "--all", "--oneline").count("\n") == 30


def test_repository_code_runs_only_after_a_yes(desk) -> None:
    desk.connect()
    assert "Allow HDR to run" in desk.do("approve", {"ids": ["ISSUE-18"], "run_tests": False}, 409)["detail"]
    assert "Choose at least one" in desk.do("approve", {"ids": ["ISSUE-2"], "run_tests": True}, 409)["detail"]
    view = desk.approve("ISSUE-21", tests=False)
    assert view["phase"] == "commit" and view["tests_before"] is None


def test_stop_while_working_and_at_the_diff_puts_the_clone_back(desk) -> None:
    desk.connect()
    desk.model.wait = 30
    desk.do("approve", {"ids": ["ISSUE-18", "ISSUE-24"], "run_tests": True})
    time.sleep(1.5)
    desk.do("stop")
    view = desk.until("stopped")
    assert desk.untouched() and "You stopped it" in finding(view, "ISSUE-18")["stopped_because"]
    desk.model.wait = 0
    desk.do("next")
    view = desk.until("commit")
    assert view["chosen"][view["at"]] == "ISSUE-24"
    view = desk.do("stop")
    assert view["phase"] == "stopped" and finding(view, "ISSUE-24")["patch"] == "unfinished-issue-24.patch" and desk.untouched()
    assert git(desk.clone, "log", "--all", "--oneline").count("\n") == 30


def test_stop_ends_a_test_that_hangs(desk) -> None:
    (desk.clone / "tests/test_slow.py").write_text("import time\n\n\ndef test_slow():\n    time.sleep(600)\n")
    git(desk.clone, "add", "-A")
    git(desk.clone, "commit", "-qm", "slow")
    desk.connect()
    desk.do("approve", {"ids": ["ISSUE-18"], "run_tests": True})
    time.sleep(2)
    began = time.monotonic()
    desk.do("stop")
    desk.until("stopped")
    assert time.monotonic() - began < 10 and desk.untouched()


def test_three_failed_tries_end_with_an_explanation(desk) -> None:
    desk.model.mode = "fails"
    desk.connect()
    view = desk.approve("ISSUE-18")
    item = finding(view, "ISSUE-18")
    assert view["phase"] == "gaveup" and len(item["tries"]) == 3 and "3 attempts failed" in item["stopped_because"] and desk.untouched()
    assert all(entry["diff"] and entry["output"] for entry in item["tries"])
    desk.do("next")
    assert desk.until("report")["findings"] and desk.branches() == ["main"]


def test_a_clone_that_cannot_be_put_back_is_not_called_clean(desk) -> None:
    """HDR's own folder disappears in the middle of a fix, so its undo cannot work."""
    desk.connect()
    ask = desk.model.ask

    def gone(*args, **options):
        shutil.rmtree(settings.hdr_work_dir)
        desk.model.ask = ask
        return ask(*args, **options)
    desk.model.ask = gone
    view = desk.approve("ISSUE-18")
    assert not desk.untouched()
    said = view["log"][-1]["text"]
    assert "could not put the clone back" in said and "is back as it was" not in said


def test_ollama_that_goes_away_is_noticed_and_the_choice_is_kept(desk) -> None:
    desk.connect()
    view = desk.approve("ISSUE-18")
    print_ = finding(view, "ISSUE-18")["print"]
    desk.patch.setattr(hdr_setup, "ollama_version", lambda: None)
    desk.patch.setattr(hdr_session, "CHECK_SECONDS", 0)
    view = desk.until("commit", lost=True)
    assert "not running any more" in view["lost"]["reason"]
    assert "not connected" in desk.do("commit", {"id": "ISSUE-18", "print": print_}, 409)["detail"]
    desk.patch.setattr(hdr_setup, "ollama_version", lambda: "0.40.0")
    view = desk.connect("commit")
    assert desk.commit(view, "report") and "hdr/issue-18" in desk.branches()


def test_a_connection_lost_in_the_middle_leaves_the_clone_clean(desk) -> None:
    desk.connect()
    keep = desk.model.ask

    def ask(*_: object) -> None:
        raise Lost("The connection to Ollama was lost.")
    desk.model.ask = ask
    desk.do("approve", {"ids": ["ISSUE-18"], "run_tests": True})
    view = desk.until("choose", lost=True)
    assert "while it was working on ISSUE-18" in view["lost"]["reason"] and desk.untouched()
    desk.model.ask = keep
    assert desk.connect()["phase"] == "choose" and desk.approve("ISSUE-18")["phase"] == "commit"


def test_plan_only_never_touches_the_clone(desk) -> None:
    desk.connect(plan_only=True)
    view = desk.do("approve", {"ids": ["ISSUE-18"], "run_tests": False})
    assert view["phase"] == "plans" and desk.untouched() and desk.branches() == ["main"]


def test_more_findings_are_read_only_when_asked(desk) -> None:
    desk.patch.setattr(hdr_session, "READ_AT_ONCE", 2)
    first = desk.connect()
    unread = [item["id"] for item in first["findings"] if item["category"] == "NOT_READ"]
    assert unread and all("next" in item["reason"] for item in first["findings"] if item["category"] == "NOT_READ")
    desk.do("read-more")
    second = desk.until("choose")
    assert len([1 for item in second["findings"] if item["category"] == "NOT_READ"]) == len(unread) - 2


def test_the_app_closing_in_the_middle_is_repaired_at_the_next_connection(desk) -> None:
    desk.connect()
    desk.approve("ISSUE-18")
    assert not desk.untouched()
    hdr_session._session = None  # as after a crash: nobody cleaned up
    assert desk.connect()["phase"] == "choose" and desk.untouched()


def test_another_website_cannot_steer_hdr(desk) -> None:
    desk.connect()
    for method, path in (("post", "session"), ("post", "session/approve"), ("post", "session/commit"), ("post", "session/undo"), ("post", "clone"), ("delete", "session")):
        response = getattr(desk.api, method)(f"{desk.base}/{path}", headers={"Origin": "https://evil.example"})
        assert response.status_code == 403, path
    assert desk.until("choose")


def test_public_mode_has_no_hdr(desk, monkeypatch) -> None:
    monkeypatch.setattr(settings, "public_analysis_mode", True)
    for path in ("setup", "session", "report.md"):
        assert desk.api.get(f"{desk.base}/{path}").status_code in {403, 409}


def test_the_computer_decides_the_suggestion() -> None:
    gb = hdr_setup.GB
    assert hdr_setup.suggest(24 * gb, {"name": "RTX", "memory": 8 * gb})["plan_only"] is False
    assert hdr_setup.suggest(16 * gb, None)["model"] == "qwen3.5:9b"
    small = {"name": "card", "memory": 6 * gb}
    assert hdr_setup.suggest(8 * gb, small, "fast") | {"reason": ""} == {"model": "qwen3.5:4b", "plan_only": False, "reason": "", "size": 3_400_000_000, "license": "Apache License 2.0", "command": "ollama pull qwen3.5:4b"}
    assert hdr_setup.suggest(8 * gb, small)["plan_only"]
    assert hdr_setup.suggest(8 * gb, None)["plan_only"] is True
    assert "could not be read" in hdr_setup.suggest(None, None)["reason"]
    assert (hdr_setup.memory() or 0) > gb


def test_a_clone_is_found_by_its_address_only(tmp_path) -> None:
    clone = make_clone(tmp_path / "a", "acme/calc")
    assert hdr_setup.is_clone_of(clone, "acme/calc") and hdr_setup.is_clone_of(clone, "Acme/Calc")
    assert not hdr_setup.is_clone_of(clone, "acme/cal") and not hdr_setup.is_clone_of(tmp_path, "acme/calc")


def test_setup_names_the_models_and_leaves_out_cloud_models(desk, monkeypatch) -> None:
    def answer(path, body=None, timeout=3):
        return {"models": [{"name": "qwen3.5:9b", "size": 6_600_000_000}, {"name": "big:cloud", "size": 0}]} if path == "/api/tags" else {"license": "                                 Apache License\n                           Version 2.0, January 2004"}
    monkeypatch.setattr(hdr_setup, "ollama", answer)
    setup = desk.api.get(f"{desk.base}/setup").json()
    assert [(row["name"], row["license"]) for row in setup["models"]] == [("qwen3.5:9b", "Apache License 2.0")]
    assert setup["ollama"] == "0.40.0" and setup["suggestions"]["fast"]["model"] and setup["suggestions"]["careful"]["model"]


assert hdr_fakes.PLAN.keys() == hdr_fakes.EDITS.keys()


# Fast, and Careful only when the person asks for it

def test_fast_fixes_with_a_failing_test_first_and_waits_for_the_commit(desk) -> None:
    view = desk.connect(speed="fast")
    assert view["speed"] == "fast" and view["max_attempts"] == 2
    view = desk.approve("ISSUE-18")
    item = finding(view, "ISSUE-18")
    assert view["phase"] == "commit" and item["failure"] and item["proven"]["before_exit"] == 1 and item["proven"]["suite_after_exit"] == 0
    assert git(desk.clone, "log", "--oneline", "main", "-1") == git(desk.clone, "log", "--oneline", "HEAD", "-1")  # nothing is committed yet
    desk.commit(view, "report")
    assert desk.untouched()


def test_after_two_failed_tries_fast_stops_and_offers_careful(desk) -> None:
    desk.model.mode = "fails"
    desk.connect(speed="fast")
    view = desk.approve("ISSUE-18")
    assert view["phase"] == "gaveup" and len(finding(view, "ISSUE-18")["tries"]) == 2 and view["careful"]
    time.sleep(0.3)
    assert desk.until("gaveup")["speed"] == "fast"  # it does not switch by itself
    assert desk.untouched()
    desk.model.mode = "works"
    view = desk.do("careful")
    assert view["speed"] == "careful" and view["max_attempts"] == 3
    view = desk.until("commit", "gaveup")
    assert view["phase"] == "commit" and any(row["actor"] == "YOU" and "Careful" in row["text"] for row in view["log"])
    view = desk.commit(view, "report")
    assert view["speed"] == "fast" and desk.untouched()


def test_careful_is_offered_once(desk) -> None:
    desk.model.mode = "fails"
    desk.connect(speed="fast")
    desk.do("careful", status=409)
    desk.approve("ISSUE-18")
    desk.do("careful")
    view = desk.until("gaveup", "commit")
    assert view["phase"] == "gaveup" and view["careful"] is None
    desk.do("careful", status=409)
    assert desk.untouched()


@pytest.mark.parametrize(("share", "warned"), [(63, True), (100, False), (None, False)])
def test_a_crowded_graphics_card_is_explained(desk, share, warned) -> None:
    desk.patch.setattr(hdr_setup, "on_graphics_card", lambda name: share)
    view = desk.connect(speed="fast")
    assert any("Only 63% of the model" in text for text in view["warnings"]) is warned
