"""The file that carries RHD's findings to HDR, and the result file that comes back.

RHD does not need HDR: a report is complete before anything here runs, and a failure here
is logged and shown on the Fixes page only. A person starts HDR: with Connect HDR, which uses a
local model (hdr_session.py), or with Claude Code and the command that the page shows.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import secrets
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import HdrPreference, Issue, PullRequest, Repository
from app.services.assessments import maintenance_review
from app.services.audit import log_audit_event
from app.services.security_intelligence import without_secrets
from app.services.triage import IssueTriage, open_triage

logger = logging.getLogger(__name__)
HANDOFF_SCHEMA, RESULT_SCHEMA = "repoguardian-handoff/1", "repoguardian-hdr-result/1"
REPORT_ONLY, REPORT_AND_FIX = "REPORT_ONLY", "REPORT_AND_FIX"
CATEGORIES = {"FIXABLE", "NEEDS_INFO", "DUPLICATE", "ALREADY_IN_PR", "NEEDS_DECISION", "NOT_IN_CODE", "NOT_READ"}
STATUSES = {"PLANNED", "IN_PROGRESS", "FIXED", "DOCS_FIXED", "NOT_REPRODUCED", "STOPPED", "UNDONE"}
STAGES = {"PLANNED", "WORKING", "DONE"}
PROJECT = Path(__file__).resolve().parents[3]
MAX_TEXT, MAX_RESULT_BYTES = 6000, 20_000_000
FOLDER = re.compile(r"\d{8}T\d{6}Z-[0-9a-f]{8}")
WITHHELD = "This report may be about security. RepoGuardian leaves its text out of the handoff. Read it on GitHub."


class HandoffError(RuntimeError):
    pass


def available() -> bool:
    """Not for visitors of a public or serverless deployment, and not in a container, where Claude Code cannot reach the files."""
    return (PROJECT / "hdr-skill").is_dir() and not settings.public_analysis_mode and not settings.is_managed_cloud


def work_root() -> Path:
    return (Path(settings.hdr_work_dir).expanduser() if settings.hdr_work_dir.strip() else PROJECT / "hdr-work").resolve()


def _root(repository_id: int) -> Path:
    return work_root() / f"repository-{repository_id}"


def _made(folder: Path) -> tuple[str, int]:
    """The name holds the second. Two handoffs of one second are told apart by when the file was written."""
    file = folder / "handoff.json"
    return folder.name[:16], file.stat().st_mtime_ns if file.exists() else 0


def _latest(repository_id: int) -> Path | None:
    root = _root(repository_id)
    folders = sorted((path for path in root.iterdir() if path.is_dir() and FOLDER.fullmatch(path.name)), key=_made) if root.is_dir() else []
    return folders[-1] if folders else None


def ready_folder(db: Session, repo: Repository) -> Path:
    """The folder of the last handoff, or of a new one when that is missing, damaged or older than the report."""
    folder = _latest(repo.id)
    if folder:
        try:
            handoff = _read(folder / "handoff.json", "The handoff file", HANDOFF_SCHEMA)
            made = datetime.fromisoformat(str(handoff.get("created_at")))
            synced = repo.last_synced_at
            if synced and synced.tzinfo is None:
                synced = synced.replace(tzinfo=UTC)
            if handoff.get("checksum") == checksum(handoff) and (not synced or made >= synced):
                return folder
        except (HandoffError, ValueError):
            pass
    return _root(repo.id) / create_handoff(db, repo)


def read_choice(repository_id: int) -> dict[str, Any]:
    """The clone and model the person used last."""
    try:
        value = json.loads((_root(repository_id) / "choice.json").read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def save_choice(repository_id: int, choice: dict[str, Any]) -> None:
    root = _root(repository_id)
    root.mkdir(parents=True, exist_ok=True)
    (root / "choice.json").write_text(json.dumps(choice, indent=1), encoding="utf-8")


def report_text(repository_id: int) -> str | None:
    folder = _latest(repository_id)
    path = folder / "hdr-report.md" if folder else None
    return path.read_text(encoding="utf-8")[:MAX_RESULT_BYTES] if path and path.is_file() else None


def checksum(value: dict[str, Any]) -> str:
    """The same calculation as in hdr-skill/scripts/hdr.py."""
    body = {key: item for key, item in value.items() if key != "checksum"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


def get_mode(db: Session, repository_id: int) -> str:
    row = db.get(HdrPreference, repository_id)
    return REPORT_AND_FIX if row and row.mode == REPORT_AND_FIX else REPORT_ONLY


def set_mode(db: Session, repo: Repository, mode: str) -> None:
    row = db.get(HdrPreference, repo.id)
    if row:
        row.mode = mode
    else:
        db.add(HdrPreference(repository_id=repo.id, mode=mode))
    label = "report and fix" if mode == REPORT_AND_FIX else "report only"
    log_audit_event(db, "HDR_MODE_CHANGED", f"Set {repo.full_name} to {label}.", actor="local-maintainer", repository_id=repo.id, metadata={"mode": mode})
    db.commit()


def _related_files(text: str, paths: list[str], pulls: list[PullRequest]) -> list[dict[str, str]]:
    """Files the issue names itself, then files of open pull requests that mention it. Both are hints."""
    found: dict[str, str] = {}
    words = {word.strip("./") for word in re.findall(r"[\w./-]+\.\w{1,5}\b", text)}
    for path in paths:
        if any(path == word or path.endswith(f"/{word}") for word in words):
            found[path] = "named in the issue"
    for pull in pulls:
        for item in pull.files or []:
            found.setdefault(str(item.get("path")), f"possible: changed by pull request #{pull.github_pr_number}, which mentions this issue")
    return [{"path": path, "basis": basis} for path, basis in list(found.items())[:10]]


def _mentions(pull: PullRequest, known: set[int]) -> list[int]:
    return sorted({int(number) for number in re.findall(r"(?<![\w/&])#(\d{1,7})\b", f"{pull.title}\n{pull.body or ''}")} & known)


def _issue_finding(item: IssueTriage, issue: Issue, paths: list[str], pulls: list[PullRequest]) -> dict[str, Any]:
    security = item.security["security_state"] != "LOW_SECURITY_SIGNAL" or item.category == "SECURITY_RELATED"
    text = f"{issue.title}\n{issue.body or ''}"
    return {
        "id": f"ISSUE-{item.number}",
        "number": item.number,
        "type": item.category,
        "priority": item.level,
        "confidence": round(float(item.classification["confidence"]), 2),
        "security": security,
        "title": f"Possible security report #{item.number}" if security else without_secrets(issue.title)[:300],
        "untrusted_text": WITHHELD if security else without_secrets(issue.body)[:MAX_TEXT],
        "missing_information": [str(name) for name in item.completeness["missing_information"]] if item.decision == "NEEDS_INFORMATION" else [],
        "possible_duplicates": [int(row["github_issue_number"]) for row in item.duplicates["duplicate_candidates"][:3]] if item.duplicates["duplicate_state"] != "UNLIKELY_DUPLICATE" else [],
        "evidence": [{"label": f"#{item.number}", "url": item.url}],
        "related_files": _related_files(text, paths, pulls),
    }


def _maintenance_findings(db: Session, repository_id: int) -> list[dict[str, Any]]:
    rows = []
    for item in maintenance_review(db, repository_id)["findings"]:
        if item["area"] == "Backlog":
            continue  # old issues are in the list themselves
        security = item["area"] == "Security"
        digest = hashlib.sha256(re.sub(r"\d+", "", f"{item['area']}|{item['title']}").encode()).hexdigest()[:6]
        files = [{"path": str(ref["file_path"]), "basis": "found by RHD"} for ref in item["evidence"] if ref.get("file_path")]
        rows.append({
            "id": f"MAINT-{digest}", "number": None, "type": "SECURITY" if security else f"MAINTENANCE_{str(item['area']).upper()}", "priority": item["severity"], "confidence": None, "security": security,
            "title": str(item["title"]), "untrusted_text": WITHHELD if security else without_secrets(f"{item['detail']} {item['recommended_action']}")[:MAX_TEXT], "missing_information": [], "possible_duplicates": [],
            "evidence": [{"label": str(ref["title"]), "url": ref["source_url"]} for ref in item["evidence"]], "related_files": files,
        })
    return rows


def build_handoff(db: Session, repo: Repository) -> dict[str, Any]:
    if not repo.last_synced_at:
        raise HandoffError("This repository has not been analyzed yet, so there is nothing to send to HDR.")
    profile = repo.profile or {}
    triage = sorted(open_triage(db, repo.id), key=lambda item: (-float(item.priority["priority_score"]), item.number))
    issues = {row.id: row for row in db.query(Issue).filter_by(repository_id=repo.id, state="OPEN")}
    pulls = db.query(PullRequest).filter_by(repository_id=repo.id, state="OPEN").order_by(PullRequest.github_pr_number).all()
    known = {item.number for item in triage}
    mentions = {pull.id: _mentions(pull, known) for pull in pulls}
    imports = profile.get("imports") or {}
    paths = sorted({*imports, *(target for targets in imports.values() for target in targets), *(str(item["path"]) for item in profile.get("largest_files") or [])})
    coverage = (repo.sync_state or {}).get("coverage") or {}
    limits = [f"open {name.replace('_', ' ')}" for name, row in coverage.items() if isinstance(row, dict) and row.get("open_limit_reached")]
    now = datetime.now(UTC)
    data: dict[str, Any] = {
        "schema": HANDOFF_SCHEMA,
        "handoff_id": f"{now:%Y%m%dT%H%M%SZ}-{secrets.token_hex(4)}",
        "created_at": now.isoformat(),
        "repository": {"full_name": repo.full_name, "github_id": repo.github_id, "default_branch": repo.default_branch, "url": repo.html_url},
        "commit": profile.get("head_sha"),
        "findings": [*(_issue_finding(item, issues[item.issue_id], paths, [pull for pull in pulls if item.number in mentions[pull.id]]) for item in triage), *_maintenance_findings(db, repo.id)],
        "open_pull_requests": [{"number": pull.github_pr_number, "title": without_secrets(pull.title)[:300], "url": pull.html_url, "mentions_issues": mentions[pull.id], "files": None if pull.files is None else [str(item.get("path")) for item in pull.files]} for pull in pulls],
        "coverage": {"limits_reached": [*limits, *(["source files"] if profile.get("limited") else [])]},
    }
    return data | {"checksum": checksum(data)}


def create_handoff(db: Session, repo: Repository, actor: str = "local-maintainer") -> str:
    if not available():
        raise HandoffError("HDR works with RepoGuardian on your own computer only.")
    data = build_handoff(db, repo)
    folder = _root(repo.id) / data["handoff_id"]
    try:
        folder.mkdir(parents=True)
        temporary = folder / "handoff.json.tmp"
        temporary.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
        os.replace(temporary, folder / "handoff.json")
    except OSError as exc:
        raise HandoffError(f"The handoff file could not be written to {folder}: {exc.strerror or exc}") from exc
    log_audit_event(db, "HDR_HANDOFF_CREATED", f"Prepared {len(data['findings'])} findings of {repo.full_name} for HDR.", actor=actor, repository_id=repo.id, metadata={"handoff_id": data["handoff_id"], "commit": data["commit"]})
    db.commit()
    return str(data["handoff_id"])


def after_analysis(db: Session, repository_id: int | None) -> None:
    """Called once a report is complete and saved. It must never raise."""
    try:
        repo = db.get(Repository, repository_id) if repository_id else None
        if repo and available() and get_mode(db, repo.id) == REPORT_AND_FIX:
            create_handoff(db, repo, actor="system")
    except Exception as exc:
        logger.exception("the handoff for HDR failed")
        try:
            db.rollback()
            reason = str(exc) if isinstance(exc, HandoffError) else "The server log has the details."
            log_audit_event(db, "HDR_HANDOFF_FAILED", f"The report is complete, but its findings could not be prepared for HDR. {reason}", repository_id=repository_id)
            db.commit()
        except Exception:
            db.rollback()
            logger.exception("the failed handoff could not be recorded")


def remove_files(repository_id: int) -> None:
    root = _root(repository_id)
    if root.is_dir():
        shutil.rmtree(root, ignore_errors=True)


def _read(path: Path, name: str, schema: str) -> dict[str, Any]:
    try:
        if path.stat().st_size > MAX_RESULT_BYTES:
            raise HandoffError(f"{name} is too large to be genuine.")
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise HandoffError(f"{name} is damaged and cannot be read.") from exc
    found = data.get("schema") if isinstance(data, dict) else None
    if found != schema:
        family = schema.rsplit("/", 1)[0]
        raise HandoffError(f"{name} uses format {found}, but this version of RepoGuardian reads {schema}. Send the report to HDR again." if str(found).startswith(f"{family}/") else f"{name} is damaged: it is not the expected kind of file.")
    return data


def _text(value: object, limit: int = 2000) -> str | None:
    return without_secrets(str(value))[:limit] if value not in (None, "") else None


def _proven(row: dict[str, Any]) -> bool:
    """HDR's word is not enough: a fix needs a commit, and a test that failed before and passes now, or a docs diff."""
    if not re.fullmatch(r"[0-9a-f]{40}", str(row.get("commit"))):
        return False
    if row["status"] == "DOCS_FIXED":
        return bool(row.get("diff"))
    test = row.get("test")
    return isinstance(test, dict) and isinstance(test.get("before_exit"), int) and test["before_exit"] != 0 and test.get("after_exit") == 0 and isinstance(test.get("suite_after_exit"), int)


def read_result(folder: Path, handoff: dict[str, Any]) -> dict[str, Any] | None:
    path = folder / "hdr-result.json"
    if not path.exists():
        return None
    data = _read(path, "HDR's result file", RESULT_SCHEMA)
    if data.get("handoff_id") != handoff["handoff_id"] or data.get("handoff_checksum") != handoff["checksum"]:
        raise HandoffError("HDR's result file belongs to another handoff.")
    rows = data.get("findings")
    if not isinstance(rows, list) or not all(isinstance(row, dict) and row.get("category") in CATEGORIES and row.get("status") in STATUSES and re.fullmatch(r"[A-Z]+-[A-Za-z0-9]+", str(row.get("id"))) for row in rows) or data.get("stage") not in STAGES:
        raise HandoffError("HDR's result file is damaged: it contains values RepoGuardian does not know.")
    clone = data.get("clone") if isinstance(data.get("clone"), dict) else {}
    return {
        "stage": data["stage"],
        "updated_at": _text(data.get("updated_at"), 40),
        "changed_since_report": clone.get("changed_since_report") is True,
        "warnings": [_text(item, 500) for item in data.get("warnings") or [] if item][:10],
        "findings": {
            str(row["id"]): {
                "source": "HDR" if row.get("source") == "HDR" else "RHD", "title": _text(row.get("title"), 300), "category": row["category"], "reason": _text(row.get("reason")),
                "file": _text(row.get("file"), 500), "line": row["line"] if isinstance(row.get("line"), int) else None, "proof": _text(row.get("proof")), "possible": row.get("certainty") == "possible",
                "status": "NOT_PROVEN" if row["status"] in {"FIXED", "DOCS_FIXED"} and not _proven(row) else row["status"],
                "branch": _text(row.get("branch"), 200), "commit": _text(row.get("commit"), 40), "note": _text(row.get("note")), "diff": _text(row.get("diff"), 20000) if row["status"] == "DOCS_FIXED" else None,
                "test": {key: _text(row["test"].get(key), 300) for key in ("command", "before_summary", "after_summary", "suite_after_summary")} if isinstance(row.get("test"), dict) else None,
            }
            for row in rows
        },
    }


def _quote(value: str) -> str:
    """Safe between double quotes in PowerShell, bash and zsh, or refused."""
    if re.search(r"[\"`$\r\n]", value):
        raise HandoffError(f"The folder {value} contains a character that cannot be put in a command. Set HDR_WORK_DIR to another folder.")
    return f'"{value}"'


def command_for(folder: Path) -> str:
    # A path inside the quoted prompt cannot have quotes of its own in every shell. HDR takes the rest of the line as the path.
    prompt = _quote(f"/hdr:fix {(folder / 'handoff.json').as_posix()}")
    return f"claude {prompt} --plugin-dir {_quote((PROJECT / 'hdr-skill').as_posix())} --add-dir {_quote(folder.as_posix())}"


def overview(db: Session, repo: Repository) -> dict[str, Any]:
    """Everything the Fixes page shows. Problems with a file are part of the answer, not a failed request."""
    result: dict[str, Any] = {"available": available(), "mode": get_mode(db, repo.id), "analyzed": bool(repo.last_synced_at), "handoff": None, "result": None, "problem": None, "findings": [], "command": None, "clone_command": None, "report_path": None}
    folder = _latest(repo.id) if result["available"] else None
    if not folder:
        return result
    try:
        handoff = _read(folder / "handoff.json", "The handoff file", HANDOFF_SCHEMA)
        if handoff.get("checksum") != checksum(handoff):
            raise HandoffError("The handoff file was changed or damaged after it was written.")
    except HandoffError as exc:
        return result | {"problem": f"{exc} Press Send to HDR to make a new one."}
    head = (repo.profile or {}).get("head_sha")
    result["handoff"] = {"id": handoff["handoff_id"], "created_at": handoff["created_at"], "commit": handoff["commit"], "findings": len(handoff["findings"]), "older_than_report": bool(repo.last_synced_at and handoff["commit"] != head)}
    outcome = None
    try:
        outcome = read_result(folder, handoff)
    except HandoffError as exc:
        result["problem"] = str(exc)
    try:
        result["command"] = command_for(folder)
    except HandoffError as exc:
        result["problem"] = str(exc)
    result["clone_command"] = f"git clone {repo.html_url}.git"
    states = (outcome or {}).pop("findings", {})
    blank = {"source": "RHD", "category": None, "reason": None, "file": None, "line": None, "proof": None, "possible": False, "status": "SENT", "branch": None, "commit": None, "note": None, "diff": None, "test": None}
    for item in handoff["findings"]:
        url = item["evidence"][0]["url"] if item["evidence"] else None
        result["findings"].append(blank | states.pop(item["id"], {}) | {"id": item["id"], "title": item["title"], "type": item["type"], "priority": item["priority"], "url": url})
    result["findings"] += [blank | row | {"id": name, "type": "FOUND_BY_HDR", "priority": None, "url": None} for name, row in states.items() if row["source"] == "HDR"]
    result["result"] = outcome
    result["report_path"] = str(folder / "hdr-report.md") if (folder / "hdr-report.md").is_file() else None
    return result
