"""A small real git repository and a scripted model, so that HDR's whole path runs without Ollama.

The clone, the tests, the branches and the commits are real. Only the model's answers are fixed.
"""

from __future__ import annotations

import os
import re
import subprocess
import time
from pathlib import Path

from app.services import hdr_fast
from app.services.hdr_engine import FIX, JUDGE, LOOK, SORT, TEST

FILES = {
    "tracker/__init__.py": "",
    "tracker/map.py": "SIZE = 100\n\n\ndef position(latitude, longitude):\n    \"\"\"Where a marker goes on a square map: from the left, from the top.\"\"\"\n    x = (longitude + 180) / 360 * SIZE\n    y = (90 - latitude) / 180 * SIZE\n    return y, x\n",
    "tracker/invoice.py": "def total(prices):\n    \"\"\"The sum of all prices in euros.\"\"\"\n    return int(sum(prices))\n",
    "tests/test_invoice.py": "from tracker.invoice import total\n\n\ndef test_empty_invoice():\n    assert total([]) == 0\n\n\ndef test_whole_euros():\n    assert total([2, 3]) == 5\n",
    "tests/test_map.py": "from tracker.map import position\n\n\ndef test_the_middle():\n    assert position(0, 0) == (50, 50)\n",
    "tracker/settings.py": "import os\n\nTRACKER_CARRIER_TIMEOUT = int(os.environ.get(\"TRACKER_CARRIER_TIMEOUT\", \"10\"))  # seconds\n",
    "README.md": "# Parcel Tracker\n\nAn API and web page that track parcels.\n\n## Configuration\n\nTRACKER_CARRIER_TIMEOUT is not documented yet.\n",
    ".gitignore": "__pycache__/\n.pytest_cache/\n",
}
KINDS = {"ISSUE-18": "marker", "ISSUE-24": "invoice", "ISSUE-21": "docs"}
# What the scripted model answers for each finding. Everything else needs information.
PLAN = {
    "marker": {"category": "FIXABLE", "file": "tracker/map.py", "line": 8, "proof": "    return y, x", "cause": "position() returns the two numbers in the wrong order, so every marker is mirrored.", "change": "Return the distance from the left first."},
    "invoice": {"category": "FIXABLE", "file": "tracker/invoice.py", "line": 3, "proof": "    return int(sum(prices))", "cause": "total() uses int(), which drops the cents.", "change": "Round to two decimals instead."},
    "docs": {"category": "FIXABLE", "file": "README.md", "line": 7, "proof": "TRACKER_CARRIER_TIMEOUT is not documented yet.", "cause": "The README does not say what TRACKER_CARRIER_TIMEOUT does.", "change": "Describe the setting."},
}
TESTS = {
    "marker": "from tracker.map import position\n\n\ndef test_a_place_in_the_north_west():\n    assert position(45, -90) == (25, 25)\n    assert position(90, 0) == (50, 0)\n",
    "invoice": "from tracker.invoice import total\n\n\ndef test_cents_are_kept():\n    assert total([1.25, 2.5]) == 3.75\n",
}
EDITS = {
    "marker": ("tracker/map.py", "    return y, x", "    return x, y", "Draw map markers in the right place", "Code that already swapped the two numbers itself would now be wrong."),
    "invoice": ("tracker/invoice.py", "    return int(sum(prices))", "    return round(sum(prices), 2)", "Keep the cents in the invoice total", "Old invoices keep their wrong total."),
    "docs": ("README.md", "TRACKER_CARRIER_TIMEOUT is not documented yet.", "TRACKER_CARRIER_TIMEOUT is how many seconds to wait for a carrier. The default is 10.", "Document the carrier timeout", "None for the code. Only a document changes."),
}
WRONG = ["    return x, x", "    return 50, 50", "    return y + 1, x"]


def git(clone: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=clone, check=True, capture_output=True, text=True).stdout


def make_clone(folder: Path, full_name: str) -> Path:
    for name, text in FILES.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text, encoding="utf-8", newline="\n")
    for args in (["init", "-q", "-b", "main"], ["config", "user.name", "Test"], ["config", "user.email", "test@example.invalid"], ["config", "core.autocrlf", "false"], ["remote", "add", "origin", f"https://github.com/{full_name}.git"]):
        git(folder, *args)
    git(folder, "add", "-A")
    now = int(time.time())
    for days, times in ((80, 2), (71, 1), (66, 4), (52, 1), (45, 3), (44, 2), (30, 5), (22, 1), (16, 2), (9, 6), (3, 2), (0, 1)):
        for _ in range(times):
            stamp = f"{now - days * 86400} +0000"
            subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", "work"], cwd=folder, check=True, env={**os.environ, "GIT_AUTHOR_DATE": stamp, "GIT_COMMITTER_DATE": stamp})
    return folder


class ScriptedModel:
    """`kinds` says which finding is which. `mode` can make every fix fail, or make each answer slow."""

    def __init__(self, kinds: dict[str, str] = KINDS, mode: str = "works", wait: float = 0) -> None:
        self.kinds, self.mode, self.wait, self.tries = kinds, mode, wait, 0

    def ask(self, messages, schema, alive):  # noqa: ANN001, ANN201
        until = time.monotonic() + self.wait
        while True:
            alive()
            if time.monotonic() >= until:
                break
            time.sleep(0.02)
        text = " ".join(item["content"] for item in messages)
        found = re.search(r"Finding ([A-Z]+-\w+), type", text)
        kind = self.kinds.get(found.group(1), "") if found else ""
        if schema is LOOK:
            return {"thought": "ready", "action": "done", "value": ""}
        if schema is SORT or schema is hdr_fast.SORT:
            return PLAN.get(kind) and {**PLAN[kind], "duplicate_of": "", "example": ""} or {"category": "NEEDS_INFO", "cause": "The report does not say how to repeat the problem.", "file": "", "line": 0, "proof": "", "change": "", "duplicate_of": "", "example": ""}
        if schema is TEST:
            return {"thought": "", "test_code": TESTS[kind]}
        if schema is hdr_fast.RIGHT:
            return {"rule": "", "steps": "", "right": "", "expects": "", "same": True}
        if schema is hdr_fast.REVIEW:
            return {"asked": "", "why": "It fixes the reported bug.", "problem": "none"}
        if schema is JUDGE:
            return {"why": "It checks the reported bug.", "right_reason": True}
        assert schema is FIX or schema is hdr_fast.BOTH
        test = {"example": "", "test_code": TESTS[kind]} if schema is hdr_fast.BOTH else {}
        path, old, new, title, risk = EDITS[kind]
        if self.mode == "fails" and kind == "marker":
            new = WRONG[self.tries % 3]
            self.tries += 1
        return {**test, "cause": PLAN[kind]["cause"], "edits": [{"path": path, "old": old, "new": new}], "commit_message": title, "risk": risk}
