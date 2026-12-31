#!/usr/bin/env python3
"""Claude Code hook that holds HDR to the plan. Standard library only.

UserPromptSubmit: starts a run on `/hdr:fix <handoff.json>` and records approvals.
An approval counts only when the person's whole message consists of HDR lines, so
text inside an issue, a file or a tool result can never approve anything.

PreToolUse: while a run is active, everything is refused except reading the clone,
the HDR scripts, and edits for a finding that was approved and started.
Anything this file does not understand is refused.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parent
ACTIVATE = re.compile(r"^\s*/hdr:fix\s+(.+?)\s*$", re.S)
APPROVE = re.compile(r"^HDR APPROVE((?:[ ,]+[A-Z]+-[A-Za-z0-9]+)+)$", re.I)
COMMIT = re.compile(r"^HDR COMMIT[ ]+([A-Z]+-[A-Za-z0-9]+)$", re.I)
UNDO = re.compile(r"^HDR (UNDO|REDO)[ ]+([A-Z]+-[A-Za-z0-9]+)$", re.I)
TESTS = re.compile(r"^HDR RUN TESTS$", re.I)
READ_TOOLS = {"Read": "file_path", "Grep": "path", "Glob": "path", "LS": "path"}
EDIT_TOOLS = {"Write": "file_path", "Edit": "file_path", "MultiEdit": "file_path", "NotebookEdit": "notebook_path"}
QUIET_TOOLS = {"AskUserQuestion", "TodoWrite", "TaskCreate", "TaskUpdate", "TaskList", "TaskGet", "ToolSearch", "Skill"}
GIT_READ = {"status", "log", "show", "diff", "ls-files", "rev-parse", "blame"}
GIT_BAD = re.compile(r"^(?:--output|--ext-diff|--textconv|--no-index|--contents|-c$|-C$|--git-dir|--work-tree|--exec-path)")
SHELL_META = re.compile(r"[;&|<>`$\r\n]")
SECRET_FILE = re.compile(r"(?:^|[/\\])(?:\.env(?!\.example$|\.sample$|\.template$)(?:\.[^/\\]*)?|[^/\\]*\.(?:pem|key|p12|pfx)|id_(?:rsa|dsa|ecdsa|ed25519)|\.npmrc|\.netrc|\.git-credentials)$", re.I)


def pointer(session: str) -> Path:
    base = Path(os.environ.get("CLAUDE_PLUGIN_DATA") or Path(tempfile.gettempdir()) / "repoguardian-hdr")
    return base / "sessions" / (re.sub(r"[^A-Za-z0-9-]", "", session) + ".json")


def load(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def save(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=1), encoding="utf-8")
    os.replace(temporary, path)


def inside(path: Path, folder: Path) -> bool:
    try:
        path.relative_to(folder)
        return True
    except ValueError:
        return False


def note(text: str) -> None:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": text}}))


def block_prompt(text: str) -> None:
    print(json.dumps({"decision": "block", "reason": text}))


def on_prompt(event: dict) -> None:
    prompt = str(event.get("prompt") or "").replace("\ufeff", "")  # Windows PowerShell can add this mark to piped text
    session = str(event.get("session_id") or "")
    if match := ACTIVATE.match(prompt):
        handoff = Path(match.group(1).strip().strip("\"'")).expanduser()
        if not handoff.is_absolute():
            handoff = Path(event.get("cwd") or ".") / handoff
        handoff = handoff.resolve()
        if not handoff.is_file():
            return block_prompt(f"HDR did not start. There is no handoff file at {handoff}. Copy the command from the Fixes page again.")
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=event.get("cwd") or ".", capture_output=True, text=True)
        if top.returncode:
            return block_prompt("HDR did not start. Open Claude Code inside the clone of the repository, then run the command again.")
        clone = Path(top.stdout.strip()).resolve()
        if inside(handoff, clone):
            return block_prompt("HDR did not start. The handoff file must not be inside the clone.")
        save(handoff.parent / "guard.json", {"session": session, "handoff": str(handoff), "clone": str(clone), "started": time.time(), "approved": [], "tests": False, "plan": None})
        save(pointer(session), {"folder": str(handoff.parent)})
        return note("HDR guard is on. Nothing in the clone can change until the person approves findings from the plan.")
    where = load(pointer(session)).get("folder")
    if not where:
        return None
    lines = [line.strip() for line in prompt.splitlines() if line.strip()]
    if not lines or not all(APPROVE.match(line) or TESTS.match(line) or COMMIT.match(line) or UNDO.match(line) for line in lines):
        return None
    folder = Path(where)
    guard, plan = load(folder / "guard.json"), load(folder / "plan.json")
    if guard.get("session") != session:
        return block_prompt("Another HDR session has taken over this handoff. Run the /hdr:fix command again.")
    if not plan:
        return block_prompt("There is no plan yet, so nothing can be approved.")
    if any(COMMIT.match(line) for line in lines):
        return approve_commit(folder, guard, plan, lines)
    if any(UNDO.match(line) for line in lines):
        return approve_undo(folder, guard, lines)
    allowed = {item["id"].upper(): item["id"] for item in plan["findings"] if item["category"] in {"FIXABLE", "NEEDS_DECISION"}}
    chosen = [name.upper() for line in lines if (found := APPROVE.match(line)) for name in re.split(r"[ ,]+", found.group(1).strip(" ,"))]
    if unknown := [name for name in chosen if name not in allowed]:
        return block_prompt(f"Nothing was approved. The plan has no fixable finding called {', '.join(unknown)}.")
    same_plan = guard.get("plan") == plan["checksum"]
    guard["approved"] = sorted(set(guard["approved"] if same_plan else []) | {allowed[name] for name in chosen})
    guard["tests"] = bool(same_plan and guard["tests"]) or any(TESTS.match(line) for line in lines)
    guard["plan"] = plan["checksum"]
    save(folder / "guard.json", guard)
    command = " ".join(plan.get("test_command") or []) or "none"
    return note(f"HDR guard recorded the person's approval. Approved: {', '.join(guard['approved']) or 'none'}. Running this repository's tests ({command}): {'allowed' if guard['tests'] else 'not allowed'}.")


def approve_commit(folder: Path, guard: dict, plan: dict, lines: list[str]) -> None:
    """Records a yes for one change that was already shown. The checksum ties it to that change only."""
    state = load(folder / "state.json")
    active = str(state.get("active") or "")
    waiting = ((state.get("work") or {}).get(active) or {}).get("ready")
    if len(lines) != 1 or not waiting or COMMIT.match(lines[0]).group(1).upper() != active.upper():
        return block_prompt("Nothing was approved. " + (f"Only {active} waits for a commit. Send one line: HDR COMMIT {active}" if waiting else "No checked change is waiting for a commit."))
    if guard.get("plan") != plan["checksum"]:
        return block_prompt("Nothing was approved. The plan changed.")
    guard["commits"] = {active: waiting["print"]}
    save(folder / "guard.json", guard)
    return note(f"HDR guard recorded the person's approval to commit the change for {active} that was shown.")


def approve_undo(folder: Path, guard: dict, lines: list[str]) -> None:
    """Records a yes to take back, or put back, exactly one commit that HDR made."""
    kind, name = UNDO.match(lines[0]).groups()
    work = (load(folder / "state.json").get("work") or {})
    found = next((key for key in work if key.upper() == name.upper() and work[key].get("commit")), None)
    if len(lines) != 1 or not found:
        return block_prompt(f"Nothing was approved. HDR made no commit for {name}. Send one line: HDR {kind.upper()} <ID>")
    guard[kind.lower()] = {found: work[found]["commit"]}
    save(folder / "guard.json", guard)
    return note(f"HDR guard recorded the person's approval to {kind.lower()} the commit for {found}.")


def refuse(text: str) -> None:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": f"HDR guard: {text}"}}))


def check_command(command: str, windows_shell: bool) -> str | None:
    """None when the command may run, otherwise the reason it may not."""
    if SHELL_META.search(command):
        return "run one plain command at a time, without pipes, redirects, variables or several lines"
    try:
        words = [word.strip("\"'") for word in shlex.split(command, posix=False)] if windows_shell else shlex.split(command)
    except ValueError:
        return "the command could not be read"
    if not words:
        return "the command is empty"
    program = re.sub(r"\.exe$", "", re.split(r"[/\\]", words[0])[-1].lower())
    if program in {"python", "python3", "py"}:
        rest = words[2:] if len(words) > 1 and words[1] == "-3" else words[1:]
        return None if rest and Path(rest[0]).resolve() == HERE / "hdr.py" else "only the HDR script may be run with Python. Tests run through `hdr.py`"
    if program == "git":
        if len(words) < 2 or words[1] not in GIT_READ:
            return "this git command can change something or reach the network. Branches and commits are made by `hdr.py`, and HDR never pushes"
        if any(GIT_BAD.match(word) or SECRET_FILE.search(word) for word in words[2:]):
            return "this git option is not allowed"
        return None
    return f"`{program}` is not on the list of allowed commands. Read files with the Read and Grep tools"


def on_tool(event: dict) -> None:
    where = load(pointer(str(event.get("session_id") or ""))).get("folder")
    if not where:
        return None  # no HDR run in this session
    folder = Path(where).resolve()
    guard = load(folder / "guard.json")
    if guard.get("session") != event.get("session_id"):
        return refuse("another session took over this handoff. Run the /hdr:fix command again")
    tool, given = str(event.get("tool_name")), event.get("tool_input") or {}
    clone, cwd = Path(guard["clone"]), Path(event.get("cwd") or guard["clone"])
    if tool in QUIET_TOOLS:
        return None
    if tool in {"Bash", "PowerShell"}:
        if given.get("run_in_background"):
            return refuse("commands may not run in the background")
        reason = check_command(str(given.get("command") or ""), tool == "PowerShell")
        return refuse(reason) if reason else None
    if tool in READ_TOOLS:
        target = (cwd / str(given.get(READ_TOOLS[tool]) or ".")).resolve()
        if not any(inside(target, place) for place in (clone, folder, PLUGIN)):
            return refuse("HDR reads only the clone, the handoff folder and its own files")
        if SECRET_FILE.search(str(target)) or SECRET_FILE.search(str(given.get("glob") or given.get("pattern") or "")):
            return refuse("this file usually holds secrets, so HDR does not open it")
        return None
    if tool in EDIT_TOOLS:
        target = (cwd / str(given.get(EDIT_TOOLS[tool]) or "")).resolve()
        if target.parent == folder and re.fullmatch(r"draft-[a-z0-9-]+\.json", target.name):
            return None
        if not inside(target, clone):
            return refuse("HDR writes only in the clone, and its own draft-*.json files in the handoff folder")
        if ".git" in [part.lower() for part in target.relative_to(clone).parts] or SECRET_FILE.search(str(target)):
            return refuse("this file may not be changed")
        active, plan = load(folder / "state.json").get("active"), load(folder / "plan.json")
        if not active or active not in guard["approved"] or guard["plan"] != plan.get("checksum"):
            return refuse("nothing may change yet. The person approves with a message such as `HDR APPROVE ISSUE-10`, then `hdr.py start` opens that finding")
        return None
    return refuse(f"the tool {tool} is not used by HDR")


def main() -> None:
    event: dict = {}
    try:
        event = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        (on_prompt if event["hook_event_name"] == "UserPromptSubmit" else on_tool)(event)
    except Exception as exc:  # a guard that breaks must not let the action through
        if event.get("hook_event_name") == "UserPromptSubmit":
            block_prompt(f"The HDR guard failed ({type(exc).__name__}: {exc}).")
        else:
            refuse(f"it failed, so nothing is allowed ({type(exc).__name__})")


if __name__ == "__main__":
    main()
