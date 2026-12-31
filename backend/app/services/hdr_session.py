"""One HDR run that the person steers from the app: connect, plan, approve, stop, undo, commit.

This file holds no rule about safety of its own. Every step goes through hdr_engine.py, which goes
through hdr-skill/scripts. A session shows only what these reported. It never makes up progress.
"""

from __future__ import annotations

import logging
import re
import subprocess
import threading
import time
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from app.services import hdr_setup
from app.services.hdr_engine import FINDING_SECONDS, LOOK, Engine, EngineError, Lost, Model, OllamaModel, Stopped
from app.services.hdr_fast import FastEngine
from app.services.hdr_tools import HDR, ToolError, is_doc

logger = logging.getLogger(__name__)
READ_AT_ONCE, DAYS, CHECK_SECONDS = 8, 84, 10
PLAN_SECONDS = 20  # Fast starts no other finding after this. The person can ask for more
STAGE = {"PLAN": 0, "TEST": 1, "FIX": 2, "PROOF": 3, "COMMIT": 4}
DONE = {"FIXED", "DOCS_FIXED"}
make_model: Callable[[str], Model] = OllamaModel


class SessionError(RuntimeError):
    """Something the person asked for is not possible now, in plain words."""


class Refused(Exception):
    def __init__(self, check: str, reason: str, next_step: str) -> None:
        super().__init__(reason)
        self.check, self.reason, self.next = check, reason, next_step


def commits_per_day(clone: Path) -> list[int]:
    """The 84 days up to the newest commit of the clone."""
    done = subprocess.run(["git", "log", "-n", "20000", "--format=%cs"], cwd=clone, capture_output=True, text=True, encoding="utf-8", errors="replace")
    days = [date.fromisoformat(line) for line in done.stdout.split() if re.fullmatch(r"\d{4}-\d\d-\d\d", line)]
    if not days:
        return [0] * DAYS
    first = max(days) - timedelta(days=DAYS - 1)
    counts = [0] * DAYS
    for day in days:
        if day >= first:
            counts[(day - first).days] += 1
    return counts


class Session:
    def __init__(self, repository_id: int, full_name: str, folder: Path, clone: str, model: str, plan_only: bool, speed: str = "fast") -> None:
        self.repository_id, self.full_name, self.folder = repository_id, full_name, folder
        self.clone, self.model, self.plan_only = clone, model, plan_only
        self.speed = speed
        self.careful: Engine | None = None  # stands in for one finding, only after the person asked for it
        self.careful_for: str | None = None
        self.id = f"{folder.name}-{time.time_ns()}"
        self.lock = threading.RLock()
        self.phase = "connecting"
        self.checks = [{"name": name, "state": "waiting"} for name in ("ollama", "clone", "model")]
        self.problem: dict[str, str] | None = None
        self.engine: Engine | None = None
        self.log: list[dict[str, Any]] = []
        self.items: dict[str, dict[str, Any]] = {}
        self.sorting: dict[str, Any] | None = None
        self.chosen: list[str] = []
        self.at, self.stage, self.attempt = 0, 0, 1
        self.failing = False
        self.commits: list[int] = []
        self.undone: list[str] = []
        self.warnings: list[str] = []
        self.lost: dict[str, str] | None = None
        self.started: float | None = None
        self.checked, self.missed = time.monotonic(), 0
        self.closed = threading.Event()
        self.back_to: str | None = None
        self.worker: threading.Thread | None = None

    # work in the background

    def _go(self, work: Callable[[], None]) -> None:
        def safely() -> None:
            try:
                work()
            except Lost as exc:
                self._lose(str(exc))
            except Exception as exc:  # the session must not hang without a word
                logger.exception("an HDR session failed")
                self._lose(f"HDR stopped because of an unexpected error ({type(exc).__name__}). The server log has the details.")
        self.worker = threading.Thread(target=safely, name="hdr", daemon=True)
        self.worker.start()

    def say(self, actor: str, text: str, tone: str | None = None, up: bool = False) -> None:
        with self.lock:
            self.log.append({"id": len(self.log), "actor": actor, "text": text, "tone": tone, "up": up})

    def _lose(self, reason: str) -> None:
        with self.lock:
            item = self._current() if self.phase in {"working", "sorting"} else None
            kept = f" {self._back()}" if item else ""
            self.lost = {"reason": f"HDR stopped answering{f' while it was working on {item}' if item else ''}. {reason}", "next": f"{kept} Your finished commits are kept. Connect again to continue.".strip()}
            if self.phase in {"working", "sorting", "connecting"}:
                self.phase = "choose" if (self.folder / "plan.json").exists() else "sorting"
        self.say("HDR", "Stopped answering.", "failed")

    # connect

    def connect(self) -> None:
        self._go(self._connect)

    def revive(self) -> None:
        """Connects again after Ollama went away. What was waiting for the person still waits."""
        with self.lock:
            self.back_to, self.phase, self.problem = self.phase, "connecting", None
            self.checks = [{"name": name, "state": "waiting"} for name in ("ollama", "clone", "model")]
        self.connect()

    def _check(self, name: str, state: str, text: str = "") -> None:
        with self.lock:
            for row in self.checks:
                if row["name"] == name:
                    row.update(state=state, text=text)

    def _connect(self) -> None:
        try:
            self._check("ollama", "asking")
            version = hdr_setup.ollama_version()
            if not version:
                raise Refused("ollama", "Ollama is not running on this computer, so HDR could not connect.", "Open Ollama from the Start menu, then connect again. Your report is unchanged.")
            self._check("ollama", "ok", f"Ollama {version} is running")
            self._check("clone", "asking")
            if not self.back_to:
                self._open_clone()
            self._check("clone", "ok", "The copy on this computer matches")
            self._check("model", "asking")
            self._ask_model()
            self._check("model", "ok", f"{self.model} answered")
            share = hdr_setup.on_graphics_card(self.model)
            self.warnings = [text for text in self.warnings if not text.startswith("Only ")]
            if share is not None and 0 < share < 80:
                self.warnings.append(f"Only {share}% of the model fits on the graphics card now, so HDR is slower. Another program may be using the card. Close it, or choose a smaller model.")
        except Refused as exc:
            self._check(exc.check, "failed", exc.reason)
            with self.lock:
                for row in self.checks:
                    if row["state"] == "waiting":
                        row["state"] = "skipped"
                self.problem, self.phase = {"reason": exc.reason, "next": exc.next}, self.back_to or "refused"
            return
        if self.closed.is_set():
            return
        with self.lock:
            self.lost, self.checked, self.missed = None, time.monotonic(), 0
            if self.back_to:
                self.phase, self.back_to = self.back_to, None
                self.say("HDR", "Connected again.")
                return
            self.say("RHD", f"Sent {len(self._engine().handoff['findings'])} findings from the report.")
            self.say("HDR", "Connected. The clone has no uncommitted changes." if not self.warnings else self.warnings[0])
            self.phase = "sorting"
        if self._plan_is_current():
            self._planned()
        else:
            self._sort()

    def _open_clone(self) -> None:
        clone = Path(self.clone).expanduser() if self.clone.strip() else None
        if not clone or not clone.is_dir():
            raise Refused("clone", "HDR needs a copy of the repository on this computer, and did not find one there.", "Choose the folder of your clone, or let HDR get a copy.")
        if not hdr_setup.is_clone_of(clone, self.full_name):
            raise Refused("clone", f"That folder is not a clone of {self.full_name}.", "Choose the folder that `git clone` made for this repository.")
        try:
            engine = (FastEngine if self.speed == "fast" else Engine)(self.folder / "handoff.json", clone, make_model(self.model), self._event)
            engine.resume()
            state = self._state()
            if state.get("active"):  # left open when the app was closed
                engine.drop(state["active"], "The app was closed before this one was finished.")
            engine.begin()
        except (EngineError, ToolError, HDR.Stop, subprocess.SubprocessError, OSError) as exc:
            raise Refused("clone", str(exc) or "The clone could not be opened.", "Fix this in the clone, then connect again. HDR changed nothing.") from None
        self.engine, self.commits = engine, commits_per_day(clone)
        self.warnings = [str(text) for text in self._state().get("warnings") or []]

    def _ask_model(self) -> None:
        """A real answer from the model. Loading it for the first time can take a minute."""
        def alive() -> None:
            if self.closed.is_set():
                raise Stopped("You cancelled the connection.")
        try:
            self._engine().model.ask([{"role": "system", "content": "Answer with one JSON object."}, {"role": "user", "content": 'Say that you are ready: thought is "ready", action is done, value is empty.'}], LOOK, alive)
        except Lost as exc:
            raise Refused("model", f"{self.model} did not answer in time. {exc}", "Close programs that use a lot of memory, or choose a smaller model. Then connect again.") from None
        except EngineError as exc:
            missing = "not installed" in str(exc)
            raise Refused("model", f"Ollama is running, but the model {self.model} is not installed." if missing else str(exc), f"Choose an installed model, or get this one with: ollama pull {self.model}" if missing else "Connect again when you are ready.") from None
        except ToolError:
            return  # it answered, only not in the right form. That is retried in every later step.

    # plan

    def _engine(self) -> Engine:
        if not self.engine:
            raise SessionError("HDR is not connected.")
        return self.careful if self.careful and self.careful_for == self._current() else self.engine

    def _state(self) -> dict[str, Any]:
        path = self.folder / "state.json"
        return HDR.read(path, "HDR's state") if path.exists() else {}

    def _plan(self) -> dict[str, Any]:
        path = self.folder / "plan.json"
        return HDR.read(path, "The plan") if path.exists() else {}

    def _plan_is_current(self) -> bool:
        plan = self._plan()
        return bool(plan) and plan.get("commit") == self._state().get("head") and any(row["category"] != "NOT_READ" for row in plan["findings"])

    def _sort(self) -> None:
        engine = self._engine()
        engine.resume()
        with self.lock:
            self.phase, self.started = "sorting", time.monotonic()
        try:
            engine.plan(READ_AT_ONCE, PLAN_SECONDS if self.speed == "fast" else None)
        except (EngineError, HDR.Stop) as exc:
            if isinstance(exc, Lost):
                raise
            self.say("HDR", f"The plan could not be made. {exc}", "failed")
        self._planned()

    def _planned(self) -> None:
        rows = self._plan().get("findings") or []
        work = self._state().get("work") or {}
        fixable = [row for row in rows if row["category"] == "FIXABLE" and row["id"] not in work]
        with self.lock:
            self.sorting, self.started, self.phase = None, None, "choose"
            self.chosen, self.at, self.stage = [], 0, 0
        unread = sum(row["category"] == "NOT_READ" for row in rows)
        self.say("HDR", f"{len(fixable)} can be {'planned' if self.plan_only else 'fixed'} here. {f'{unread} are not read yet. ' if unread else ''}Waiting for your choice.")

    def read_more(self) -> None:
        self._need("choose", "report", "plans", "undone")
        self.say("YOU", "Asked HDR to read more findings.")
        with self.lock:
            self.phase = "sorting"
        self._go(self._sort)

    # what the engine reports

    def _current(self) -> str | None:
        return self.chosen[self.at] if self.at < len(self.chosen) else None

    def _event(self, kind: str, data: dict[str, Any]) -> None:
        with self.lock:
            if kind == "sorting":
                self.sorting = data
                self.say("HDR", f"Reads {data['id']}.")
                return
            name = self._current()
            if not name or self.phase != "working":
                return
            item = self.items.setdefault(name, {"tries": []})
            if kind == "step" and data["step"] == "start" and data["ok"]:
                self.say("HDR", f"Opened {name} on a local branch.")
                self._stage(STAGE["FIX"] if item.get("docs") else STAGE["TEST"])
            elif kind == "test":
                self._stage(STAGE["TEST"])
                item.update(test_file=data["test"], test=HDR.clean(data["code"], 8000), failure=None)
                self.say("HDR", f"Wrote a new test in {data['test']}.")
            elif kind == "reproduced":
                item["failure"] = tail(data["output"])
                self.failing = True
                self.say("HDR", "The new test fails, as expected.", "failed")
            elif kind == "fixing":
                self._stage(STAGE["FIX"])
                self.attempt = data["attempt"]
            elif kind == "changed":
                item.update(diff=data["diff"], cause=HDR.clean(data["cause"], 1500))
                self.say("HDR", f"Try {data['attempt']} of {self._engine().tries}. Changed the code and started all tests.")
                self._stage(STAGE["PROOF"])
            elif kind == "review":
                self.say("HDR", "Reads its own change once more.")
            elif kind == "rejected":
                item["tries"].append({"diff": data["diff"], "cause": HDR.clean(data["cause"], 1500), "result": "HDR's second look doubted this change.", "output": HDR.clean(data["why"], 1000)})
                self.say("HDR", "Its second look doubted the change, so it took it back and tries again.", "failed")
            elif kind == "failed":
                self.failing = True
                why = "Other tests fail now." if "other tests fail" in data["output"] else "The new test still fails."
                item["tries"].append({"diff": item.get("diff"), "cause": item.get("cause"), "result": why, "output": tail(data["output"])})
                self.say("HDR", why, "failed")

    def _stage(self, stage: int) -> None:
        self.stage, self.failing = stage, False

    # approve, stop, undo

    def _need(self, *phases: str) -> None:
        if self.lost:
            raise SessionError("HDR is not connected. Connect again first.")
        if self.phase not in phases:
            raise SessionError("HDR is in another step now. Look at the current state, then try again.")

    def approve(self, ids: list[str], run_tests: bool) -> None:
        with self.lock:
            self._need("choose")
            rows = {row["id"]: row for row in self._plan().get("findings") or [] if row["category"] == "FIXABLE"}
            state = self._state().get("work") or {}
            ids = list(dict.fromkeys(ids))
            if not ids or any(name not in rows or (state.get(name) or {}).get("status") in DONE for name in ids):
                raise SessionError("Choose at least one finding that HDR can fix.")
            self.chosen, self.at = ids, 0
            if self.plan_only:
                self.say("YOU", f"Asked for {'the plan' if len(ids) == 1 else 'the plans'}: {', '.join(ids)}.")
                self.say("HDR", f"{'The plan is' if len(ids) == 1 else 'The plans are'} ready. No file was changed.")
                self.phase = "plans"
                return
            if not run_tests and any(not is_doc(rows[name]["file"] or "") for name in ids):
                raise SessionError("A code fix needs proof from tests. Allow HDR to run this project's tests, or choose only documents.")
            try:
                self._engine().approve(ids, run_tests)
            except EngineError as exc:
                raise SessionError(str(exc)) from None
            for name in ids:
                self.items[name] = {"tries": [], "docs": is_doc(rows[name]["file"] or "")}
            self.say("YOU", f"Approved {', '.join(ids)}{' and running the tests' if run_tests else ''}.")
            self.phase = "working"
        self._go(self._work)

    def _work(self) -> None:
        engine, name = self._engine(), self._current()
        engine.resume()
        if not name:
            return self._report()
        with self.lock:
            self.phase, self.attempt, self.started = "working", 1, time.monotonic()
            self._stage(STAGE["PLAN"])
            self.items[name].update(tries=[], reason=None)
        self.say("HDR", f"Started {name}. " + ("" if self.items[name].get("docs") else "First it runs all tests on the code as it is."))
        try:
            result = engine.fix(name)
        except (EngineError, ToolError, HDR.Stop) as exc:
            result = {"id": name, "status": "STOPPED", "reason": str(exc)}
        if engine.lost:
            raise Lost(str(result.get("reason") or ""))
        item = self.items[name]
        with self.lock:
            self.started = None
            if result["status"] == "WAITING":
                ready = ((self._state().get("work") or {}).get(name) or {})["ready"]
                diff = result["diff"]
                diff = diff[diff.index("diff --git") : diff.rindex("\nCommit message:")] if "diff --git" in diff else diff
                item.update(whole=diff.strip(), cause=HDR.clean(result["cause"], 1500), risk=HDR.clean(result["risk"], 800), message=ready["message"], print=ready["print"], proof=ready["result"].get("test"), files=ready["files"])
                self.failing = False
                self.stage = STAGE["FIX"] if item["docs"] else STAGE["PROOF"]
                self.phase = "commit"
                self.say("HDR", "Only a document changed. Read the change, then decide." if item["docs"] else "The new test now passes, and no other test broke.", None if item["docs"] else "proven")
                return
            item["reason"] = HDR.clean(result.get("reason") or "No new test could show the bug, so HDR changed nothing.", 1500)
            stopped = engine.stopping.is_set()
            self.phase = "stopped" if stopped else "gaveup"
            item["patch"], item["not_back"] = self._patch(name), engine.not_back
            self.say("HDR", f"{'Stopped' if stopped else 'Gave up on this one'}. {self._back()}" + (f" The last change is saved as {item['patch']}." if item["patch"] else ""), None if stopped else "failed")

    def _back(self) -> str:
        """Said only when it is true: putting the clone back can fail, for example when HDR's folder is gone."""
        if self.engine and self.engine.not_back:
            return "HDR could not put the clone back as it was. It may still be on a branch that starts with hdr/. Look at it before you go on."
        return "The clone is back as it was."

    def _patch(self, name: str) -> str | None:
        path = self.folder / f"unfinished-{name.lower()}.patch"
        return path.name if path.exists() else None

    def commit(self, name: str, seen: str) -> None:
        with self.lock:
            self._need("commit")
            item = self.items.get(name) or {}
            if name != self._current() or seen != item.get("print"):
                raise SessionError("This is not the change that waits. Read the change that is shown now, then decide.")
            self.say("YOU", "Approved the commit.")
            try:
                self._engine().approve_commit(name)
            except EngineError as exc:
                raise SessionError(str(exc)) from None
            work = (self._state().get("work") or {})[name]
            item.update(branch=work["branch"], commit=work["commit"])
            self.stage = STAGE["COMMIT"]
            self.say("HDR", f"Committed {work['commit'][:7]} on {work['branch']}. Nothing was pushed.")
            self.at += 1
            self.phase = "working"
        self._go(self._work)

    def stop(self) -> None:
        with self.lock:
            self._need("working", "commit", "sorting")
            self.say("YOU", "Pressed Stop.")
            engine = self._engine()
            if self.phase != "commit":
                engine.stop()
                return
            name = str(self._current())
            try:
                engine.drop(name, "You said no to this change.")
            except EngineError as exc:
                raise SessionError(str(exc)) from None
            self.items[name].update(patch=self._patch(name), reason="You said no to this change.")
            self.phase = "stopped"
            self.say("HDR", f"The clone is back as it was. The change is saved as {self.items[name]['patch']}.")

    def go_on(self) -> None:
        """After a stop or a failed fix: the next chosen finding, or the report."""
        with self.lock:
            self._need("stopped", "gaveup", "undone")
            if self.phase != "undone":
                self.at += 1
            self.phase = "working"
        self._go(self._work)

    def careful_model(self) -> str | None:
        """What Careful would use for the finding that Fast gave up on. None when there is nothing to offer."""
        if self.speed != "fast" or self.phase != "gaveup" or self.careful_for == self._current():
            return None
        return hdr_setup.careful_model(self.model)

    def try_careful(self) -> None:
        """One finding again, more slowly. Runs only when the person asks for it."""
        with self.lock:
            self._need("gaveup")
            model, name = self.careful_model(), self._current()
            if not model or not name or not self.engine:
                raise SessionError("Careful was already used for this finding.")
            self.careful = Engine(self.folder / "handoff.json", Path(self.engine.clone), make_model(model), self._event)
            self.careful_for = name
            self.say("YOU", f"Asked for Careful with {model}.")
            self.phase = "working"
        self._go(self._work)

    def again(self) -> None:
        with self.lock:
            self._need("stopped", "gaveup", "undone", "plans", "report")
            self.phase, self.chosen, self.at, self.stage = "choose", [], 0, 0

    def _report(self) -> None:
        with self.lock:
            ok, out = self._engine().step("report")
            self.phase, self.at = "report", len(self.chosen)
            self.say("HDR", "Wrote the fix report. Nothing was pushed." if ok else out.split("HDR STOPPED: ")[-1], None if ok else "failed")

    def undo(self, redo: bool = False) -> None:
        with self.lock:
            self._need("stopped", "gaveup", "undone", "report", "choose")
            work = self._state().get("work") or {}
            done = [name for name, row in work.items() if row.get("status") in DONE]
            name = next((row for row in reversed(self.undone) if (work.get(row) or {}).get("status") == "UNDONE"), None) if redo else next((row for row in reversed([*[n for n in done if n not in self.chosen], *[n for n in self.chosen if n in done]])), None)
            if not name:
                raise SessionError("There is nothing to put back." if redo else "There is no commit to undo.")
            kind = "redo" if redo else "undo"
            engine = self._engine()
            try:
                engine._say(f"HDR {kind.upper()} {name}")
                engine.must(kind, name)
            except EngineError as exc:
                raise SessionError(str(exc)) from None
            commit, branch = work[name]["commit"][:7], work[name]["branch"]
            if redo:
                self.undone.remove(name)
                self.say("YOU", f"Put the fix for {name} back.")
                self.say("HDR", f"{commit} is back on {branch}.")
            else:
                self.undone.append(name)
                self.say("YOU", f"Undid the commit for {name}.", up=True)
                self.say("HDR", f"Took back {commit}. The change is saved as undone-{name.lower()}.patch.", up=True)
            if redo:
                self._report()
            else:
                engine.step("report")
                self.phase = "undone"

    def close(self) -> None:
        """Ends the connection. A change that still waits is saved as a patch, and the clone goes back to how it was."""
        self.closed.set()
        with self.lock:
            engine, phase, name = self.engine, self.phase, self._current()
        for active in (engine, self.careful):
            if active:
                active.stop()
        if self.worker and self.worker.is_alive():
            self.worker.join(timeout=20)
        if engine and phase == "commit" and name:
            engine.drop(name, "You disconnected before you approved this change.")
        for active in (engine, self.careful):
            if active and isinstance(active.model, OllamaModel):
                try:
                    hdr_setup.ollama("/api/generate", {"model": active.model.model, "keep_alive": 0}, timeout=5)  # gives the memory back
                except (OSError, ValueError):
                    pass

    # what the page shows

    def _heartbeat(self) -> None:
        """While HDR waits for the person, two missed checks in a row mean that the connection is gone."""
        if self.lost or self.phase in {"connecting", "refused", "working", "sorting"} or time.monotonic() - self.checked < CHECK_SECONDS:
            return
        self.checked = time.monotonic()
        self.missed = 0 if alive() else self.missed + 1
        if self.missed >= 2:
            self._lose("Ollama is not running any more.")

    def view(self) -> dict[str, Any]:
        self._heartbeat()
        with self.lock:
            plan, state = self._plan(), self._state()
            work = state.get("work") or {}
            words = HDR.read(self.folder / "draft-report.json", "draft-report.json") if (self.folder / "draft-report.json").exists() else {}
            given = {item["id"]: item for item in (self.engine.handoff["findings"] if self.engine else [])}
            findings = []
            for row in (plan.get("findings") or []) if self.phase != "sorting" or self.sorting is None else []:
                done, item, said = work.get(row["id"]) or {}, self.items.get(row["id"]) or {}, words.get(row["id"]) or {}
                evidence = (given.get(row["id"]) or {}).get("evidence") or []
                findings.append({key: row.get(key) for key in ("id", "source", "title", "type", "priority", "category", "reason", "file", "line", "proof", "change", "certainty", "pull_request", "duplicate_of")} | {
                    "docs": is_doc(row.get("file") or ""), "url": evidence[0].get("url") if evidence else None, "status": done.get("status", "PLANNED"),
                    "cause": item.get("cause") or HDR.clean(said.get("cause"), 1500) or row.get("reason"), "risk": item.get("risk") or HDR.clean(said.get("risk"), 800) or None,
                    "test_file": item.get("test_file"), "test": item.get("test"), "failure": item.get("failure"), "diff": item.get("diff"), "whole": item.get("whole") or done.get("diff"),
                    "tries": item.get("tries") or [], "stopped_because": item.get("reason") or done.get("note"), "patch": item.get("patch"), "not_back": bool(item.get("not_back")), "message": item.get("message") or said.get("pr_title"), "print": item.get("print"),
                    "proven": item.get("proof") or done.get("test"), "files": item.get("files") or done.get("files") or [], "branch": done.get("branch"), "commit": done.get("commit"),
                })
            command = " ".join(plan.get("test_command") or []) or None
            baseline = state.get("baseline") or {}
            return {
                "id": self.id, "repository_id": self.repository_id, "repository": self.full_name, "model": self.model, "plan_only": self.plan_only, "clone": self.clone, "phase": self.phase, "checks": [dict(row) for row in self.checks],
                "problem": self.problem, "lost": self.lost, "sorting": self.sorting, "warnings": self.warnings, "test_command": command, "tests_before": baseline.get("summary"), "commits_per_day": self.commits,
                "findings": findings, "chosen": self.chosen, "at": self.at, "stage": self.stage, "attempt": self.attempt, "max_attempts": self._engine().tries if self.engine else HDR.MAX_ATTEMPTS, "speed": "careful" if self.careful_for and self.careful_for == self._current() else self.speed, "careful": self.careful_model(), "failing": self.failing, "undone": list(self.undone), "log": self.log[-200:],
                "seconds": round(time.monotonic() - self.started) if self.started else None, "limit_seconds": FINDING_SECONDS, "folder": str(self.folder),
            }


def alive() -> bool:
    return hdr_setup.ollama_version() is not None


def tail(output: str) -> str:
    """The part of a test run that says why, without HDR's own lines."""
    lines = [line for line in output.splitlines() if not line.startswith(("Recorded:", "HDR STOPPED:"))]
    return HDR.clean("\n".join(lines[-28:]).strip(), 3000)


# One session for the whole app: there is one graphics card, and one place to approve things.
_lock = threading.Lock()
_session: Session | None = None


def current(repository_id: int | None = None) -> Session | None:
    found = _session
    return found if found and (repository_id is None or found.repository_id == repository_id) else None


def open_session(repository_id: int, full_name: str, folder: Path, clone: str, model: str, plan_only: bool, speed: str = "fast") -> Session:
    global _session
    with _lock:
        old = _session
        if old and old.repository_id != repository_id and old.phase != "refused" and not old.lost:
            raise SessionError(f"HDR is connected to {old.full_name}. Disconnect it on that Fixes page first.")
        if old and old.repository_id == repository_id and old.phase != "refused" and not old.lost:
            return old
        if old and old.lost and old.repository_id == repository_id and old.model == model and old.speed == speed and old.engine and old.phase not in {"connecting", "sorting", "refused"}:
            old.revive()
            return old
        if old:
            old.close()
        _session = Session(repository_id, full_name, folder, clone, model, plan_only, speed)
        if old and old.repository_id == repository_id and old.folder == folder:
            _session.items, _session.undone = old.items, old.undone
        _session.connect()
        return _session


def close_session(repository_id: int | None = None) -> None:
    global _session
    with _lock:
        found = current(repository_id)
        if found:
            _session = None
    if found:
        found.close()
