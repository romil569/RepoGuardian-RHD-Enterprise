"""What HDR needs on this computer: memory, Ollama, a model and a clone. Reads only, except where a person asks for a copy."""

from __future__ import annotations

import ctypes
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any
from urllib.request import ProxyHandler, Request, build_opener

from app.services.hdr_handoff import PROJECT, HandoffError, work_root

OLLAMA = "http://127.0.0.1:11434"
# Size on disk and license as shown on ollama.com. Measured on one laptop with 10 bugs, see docs/hdr.md.
MODELS: dict[str, dict[str, Any]] = {
    "qwen3.5:9b": {"size": 6_600_000_000, "license": "Apache License 2.0", "note": "Careful: fixed 16 of 20 test bugs in our own check."},
    "qwen3.5:4b": {"size": 3_400_000_000, "license": "Apache License 2.0", "note": "Fast: fixed 13 of 20 test bugs in our own check."},
}
FIXES_WITH, PLANS_WITH, FAST = "qwen3.5:9b", "qwen3.5:4b", "qwen3.5:4b"
GB = 1024**3


def ollama(path: str, body: dict[str, Any] | None = None, timeout: float = 3) -> dict[str, Any]:
    """Raises OSError or ValueError when Ollama does not answer."""
    request = Request(f"{OLLAMA}{path}", data=json.dumps(body).encode() if body is not None else None, headers={"Content-Type": "application/json"})
    with build_opener(ProxyHandler({})).open(request, timeout=timeout) as response:
        value = json.loads(response.read())
    return value if isinstance(value, dict) else {}


def ollama_version() -> str | None:
    try:
        return str(ollama("/api/version")["version"])[:40]
    except (OSError, ValueError, KeyError):
        return None


def installed_models() -> list[dict[str, Any]]:
    try:
        rows = ollama("/api/tags").get("models") or []
    except (OSError, ValueError):
        return []
    found = []
    for row in rows[:40]:
        name = str(row.get("name") or "")[:120]
        if not name or row.get("remote_host") or name.endswith("cloud"):
            continue  # a cloud model would send code to another company's computer
        found.append({"name": name, "size": int(row.get("size") or 0), "license": license_of(name), "note": (MODELS.get(name) or {"note": "Not measured with HDR."})["note"]})
    return found


def on_graphics_card(name: str) -> int | None:
    """How much of the loaded model is on the graphics card, in percent. The rest runs on the processor, which is much slower."""
    try:
        row = next(row for row in ollama("/api/ps").get("models") or [] if row.get("name") == name)
        return round(100 * int(row["size_vram"]) / int(row["size"]))
    except (OSError, ValueError, KeyError, TypeError, StopIteration, ZeroDivisionError):
        return None


def careful_model(now: str) -> str:
    """The more accurate model when it is installed. Otherwise Careful works more slowly with the present one."""
    return FIXES_WITH if any(row["name"] == FIXES_WITH for row in installed_models()) else now


def license_of(name: str) -> str | None:
    """The name of the license, from the license text that came with the model."""
    try:
        text = str(ollama("/api/show", {"model": name}).get("license") or "")
    except (OSError, ValueError):
        return None
    if re.search(r"Apache License\s+Version 2\.0", text):
        return "Apache License 2.0"
    return next((line.strip()[:80] for line in text.splitlines() if line.strip()), None)


def memory() -> int | None:
    if os.name == "nt":
        class Status(ctypes.Structure):
            _fields_ = [("size", ctypes.c_ulong), ("load", ctypes.c_ulong), *((name, ctypes.c_ulonglong) for name in ("total", "free", "page_total", "page_free", "virtual_total", "virtual_free", "extended"))]
        status = Status(size=ctypes.sizeof(Status))
        return int(status.total) if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)) else None  # type: ignore[attr-defined]
    try:
        return os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
    except (AttributeError, OSError, ValueError):
        return None


def graphics() -> dict[str, Any] | None:
    """An NVIDIA card and its memory. Other cards are not detected, and the page says so."""
    program = shutil.which("nvidia-smi")
    if not program:
        return None
    try:
        done = subprocess.run([program, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5)
        name, size = done.stdout.strip().splitlines()[0].rsplit(",", 1)
        return {"name": name.strip()[:80], "memory": int(size) * 1024**2}
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None


def suggest(ram: int | None, card: dict[str, Any] | None, speed: str = "careful") -> dict[str, Any]:
    """Plan-only is offered where writing fixes would be too slow or would not fit."""
    room = card["memory"] if card else 0
    if speed == "fast" and 5 * GB <= room < 7 * GB:
        name, plan_only, reason = FAST, False, "This graphics card has enough memory for the small, fast model."
    elif room >= 7 * GB or (ram or 0) >= 15 * GB:
        name, plan_only = FAST if speed == "fast" else FIXES_WITH, False
        reason = "This computer has enough memory to write fixes." if room >= 7 * GB else "This computer has enough memory to write fixes, but no fast graphics card was found, so it can be slow."
    elif (ram or 0) >= 7 * GB:
        name, plan_only, reason = PLANS_WITH, True, "This computer has too little memory for the larger model, so HDR plans fixes and does not write them."
    else:
        name, plan_only, reason = PLANS_WITH, True, "This computer has very little memory. Even plans may be slow, or may not work." if ram else "The memory of this computer could not be read."
    return {"model": name, "plan_only": plan_only, "reason": reason, "size": MODELS[name]["size"], "license": MODELS[name]["license"], "command": f"ollama pull {name}"}


# the clone

def _config(folder: Path) -> Path | None:
    git = folder / ".git"
    return git / "config" if git.is_dir() else None


def is_clone_of(folder: Path, full_name: str) -> bool:
    config = _config(folder)
    if not config:
        return False
    try:
        text = config.read_text(encoding="utf-8", errors="replace")[:20_000]
    except OSError:
        return False
    return bool(re.search(rf"github\.com[/:]{re.escape(full_name)}(?:\.git)?/?\s*$", text, re.I | re.M))


def find_clones(full_name: str, seconds: float = 2.0) -> list[str]:
    """Looks three levels deep in the folders where people keep projects."""
    home, until, found = Path.home(), time.monotonic() + seconds, []
    starts = [work_root() / "clones", PROJECT.parent, *(home / name for name in ("Desktop", "Documents", "Downloads", "source/repos", "Projects", "projects", "code", "dev", "work", "GitHub", "OneDrive/Desktop", "OneDrive/Documents"))]
    level = [folder for folder in dict.fromkeys(starts) if folder.is_dir()]
    for _ in range(4):
        below: list[Path] = []
        for folder in level:
            if time.monotonic() > until or len(found) >= 5:
                return list(dict.fromkeys(found))
            if is_clone_of(folder, full_name):
                found.append(str(folder))
                continue
            try:
                below += [Path(entry.path) for entry in os.scandir(folder) if entry.is_dir(follow_symlinks=False) and not entry.name.startswith((".", "$")) and entry.name not in {"node_modules", "AppData", ".venv", "venv"}]
            except OSError:
                continue
        level = below[:2000]
    return list(dict.fromkeys(found))


def make_clone(full_name: str) -> str:
    """Runs only when the person asks for it. Gets the public repository from GitHub; none of its code runs."""
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", full_name) or not shutil.which("git"):
        raise HandoffError("Git is not installed. Install it, then try again.")
    folder = work_root() / "clones" / full_name.replace("/", "--")
    if is_clone_of(folder, full_name):
        return str(folder)
    if folder.exists():
        raise HandoffError(f"The folder {folder} exists, but it is not a clone of {full_name}. Rename it, then try again.")
    folder.parent.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"}
    part = folder.with_name(f"{folder.name}.part-{os.getpid()}-{int(time.time())}")
    try:
        done = subprocess.run(["git", "clone", "--quiet", f"https://github.com/{full_name}.git", str(part)], env=env, capture_output=True, text=True, timeout=900)
    except subprocess.TimeoutExpired:
        raise HandoffError("Getting the copy took more than 15 minutes, so it was stopped.") from None
    if done.returncode:
        raise HandoffError(f"Git could not get a copy: {done.stderr.strip().splitlines()[-1][:200] if done.stderr.strip() else 'no reason given'}")
    part.rename(folder)
    return str(folder)
