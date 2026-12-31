"""Release readiness and maintenance reviews built from synced evidence."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Commit, Issue, PullRequest, Release, Repository
from app.services.issue_analysis import as_utc
from app.services.pr_intelligence import open_pr_risks
from app.services.triage import open_triage

OK, ATTENTION, BLOCKER, UNKNOWN = "OK", "ATTENTION", "BLOCKER", "UNKNOWN"


def hub_name(path: str) -> str:
    """Go imports a folder, not a file, so the folder is named."""
    folder = path.rpartition("/")[0]
    return f"the Go package {folder or 'in the root folder'}" if path.endswith(".go") else path


def _are(rows: list, noun: str) -> str:
    return f"1 {noun} is" if len(rows) == 1 else f"{len(rows)} {noun}s are"


def _repo(db: Session, repository_id: int) -> Repository:
    repo = db.get(Repository, repository_id)
    if not repo:
        raise ValueError("Repository not found")
    return repo


def file_ref(repo: Repository, path: str, line: int | None = None) -> dict[str, object]:
    ref = (repo.profile or {}).get("head_sha") or repo.default_branch
    return {"source_type": "FILE", "title": path, "file_path": path, "start_line": line, "source_url": f"{repo.html_url}/blob/{ref}/{path}{f'#L{line}' if line else ''}"}


def _pr_ref(item: dict[str, Any]) -> dict[str, object]:
    return {"source_type": "PULL_REQUEST", "source_id": item["pull_request_id"], "github_number": item["github_pr_number"], "title": item["title"], "source_url": item["url"]}


def release_readiness(db: Session, repository_id: int) -> dict[str, object]:
    """A checklist, not a verdict: every line shows its evidence or says it is unknown."""
    repo = _repo(db, repository_id)
    profile = repo.profile or {}
    hygiene = profile.get("hygiene") or {}
    triage = open_triage(db, repository_id)
    releases = db.query(Release).filter_by(repository_id=repository_id).order_by(Release.published_at.desc().nullslast()).all()
    latest = releases[0] if releases else None
    since = as_utc(latest.published_at) if latest else None
    checks: list[dict[str, object]] = []

    def check(name: str, status: str, summary: str, evidence: list[dict[str, object]] | None = None) -> None:
        checks.append({"name": name, "status": status, "summary": summary, "evidence": (evidence or [])[:6]})

    synced = repo.last_synced_at is not None
    if not synced:
        check("Issues", UNKNOWN, "This repository has not been synced yet.")
    else:
        critical = [item for item in triage if item.level == "CRITICAL"]
        high = [item for item in triage if item.level == "HIGH"]
        check("Critical issues", BLOCKER if critical else OK, f"{_are(critical, 'open issue')} rated critical." if critical else "No open issue is rated critical.", [item.evidence() for item in critical])
        check("High-priority issues", ATTENTION if high else OK, f"{_are(high, 'open issue')} rated high priority." if high else "No open issue is rated high priority.", [item.evidence() for item in high])
        security = [item for item in triage if item.security["security_state"] == "HIGH_SECURITY_SIGNAL"]
        check("Security reports", BLOCKER if security else OK, f"{len(security)} open issue{' contains' if len(security) == 1 else 's contain'} strong security wording. Review before releasing." if security else "No open issue contains strong security wording.", [item.evidence() for item in security])
        regressions = [item for item in triage if item.release["regression_state"] != "NO_RELEASE_CORRELATION" and item.category in {"BUG", "PERFORMANCE", "SECURITY_RELATED"}]
        check("Possible regressions", ATTENTION if regressions else OK, f"RepoGuardian recognized {len(regressions)} open bug report{'' if len(regressions) == 1 else 's'} that read{'s' if len(regressions) == 1 else ''} like a regression: something that worked before, or a problem tied to a release or upgrade." if regressions else "No open bug report was recognized as a regression.", [item.evidence() for item in regressions])
        risky = [item for item in open_pr_risks(db, repository_id) if item["risk_level"] == "HIGH"]
        check("High-risk open pull requests", ATTENTION if risky else OK, f"{_are(risky, 'open pull request')} rated high risk. Decide what belongs in this release." if risky else "No open pull request is rated high risk.", [_pr_ref(item) for item in risky])
    findings = [item for item in profile.get("secret_findings") or [] if not item.get("in_tests")]
    if not profile:
        check("Credentials in source", UNKNOWN, "The source has not been read yet.")
        check("Tests and CI", UNKNOWN, "The source has not been read yet.")
        check("Changelog", UNKNOWN, "The source has not been read yet.")
    else:
        check("Credentials in source", BLOCKER if findings else OK, f"{len(findings)} file{' contains' if len(findings) == 1 else 's contain'} credential-shaped text or may be sensitive. Check whether the values are real." if findings else "No credential-shaped text was found in the files that were read.", [file_ref(repo, str(item["path"]), item.get("line")) for item in findings])
        missing = [name for name, key in (("tests", "tests"), ("a CI workflow", "ci")) if not hygiene.get(key)]
        check("Tests and CI", ATTENTION if missing else OK, f"The repository has no {' and no '.join(item.removeprefix('a ') for item in missing)}." if missing else "Tests and a CI workflow are present. Whether they pass was not checked.", [file_ref(repo, str(hygiene[key])) for key in ("tests", "ci") if hygiene.get(key)])
        check("Changelog", OK if hygiene.get("changelog") else ATTENTION, "A changelog file is present." if hygiene.get("changelog") else "No changelog file was found.", [file_ref(repo, str(hygiene["changelog"]))] if hygiene.get("changelog") else [])
    check("Build status", UNKNOWN, "RepoGuardian does not read CI results, so check that the latest build passes.")

    merged = [row for row in db.query(PullRequest).filter_by(repository_id=repository_id) if row.merged_at and (since is None or as_utc(row.merged_at) > since)]
    commits = db.query(Commit).filter_by(repository_id=repository_id).all()
    unreleased = [row for row in commits if row.committed_at and (since is None or as_utc(row.committed_at) > since)]
    statuses = {str(item["status"]) for item in checks if item["name"] != "Build status"}
    state = "UNKNOWN" if not synced else "HIGH_ATTENTION" if BLOCKER in statuses else "WATCH" if statuses & {ATTENTION, UNKNOWN} else "READY"
    return {
        "repository_id": repository_id,
        "state": state,
        "summary": {
            "UNKNOWN": "There is not enough synced data to judge a release.",
            "HIGH_ATTENTION": "Resolve or rule out the blocking checks before releasing.",
            "WATCH": "Nothing blocks a release, but some checks need a decision or could not be made.",
            "READY": "No check raised a concern. Confirm that the build passes before releasing.",
        }[state],
        "checks": checks,
        "latest_release": {"tag": latest.tag, "url": latest.html_url, "published_at": as_utc(latest.published_at)} if latest else None,
        "since_last_release": {
            "merged_pull_requests": len(merged),
            "merged_capped": bool((((repo.sync_state or {}).get("coverage") or {}).get("pull_requests") or {}).get("limit_reached")),
            "commits": len(unreleased),
            "commits_capped": len(unreleased) == len(commits) and len(commits) >= settings.sync_limits["commits"],
            "items": [{"source_type": "PULL_REQUEST", "source_id": row.id, "github_number": row.github_pr_number, "title": row.title, "source_url": row.html_url} for row in sorted(merged, key=lambda row: as_utc(row.merged_at), reverse=True)[:12]],
        },
        "limitations": ["Based on synced issues, pull requests and source files. CI results, test results and deployments were not checked."],
    }


def maintenance_review(db: Session, repository_id: int) -> dict[str, object]:
    repo = _repo(db, repository_id)
    profile = repo.profile or {}
    now = datetime.now(UTC)
    cutoff = now - timedelta(days=settings.stale_issue_days)
    findings: list[dict[str, object]] = []

    def add(area: str, severity: str, title: str, detail: str, action: str, evidence: list[dict[str, object]]) -> None:
        findings.append({"area": area, "severity": severity, "title": title, "detail": detail, "recommended_action": action, "evidence": evidence[:6]})

    if profile:
        hygiene = profile.get("hygiene") or {}
        for key, label, severity in (("tests", "automated tests", "HIGH"), ("ci", "a CI workflow", "MEDIUM"), ("license", "a license", "MEDIUM"), ("readme", "a README", "MEDIUM"), ("contributing", "a contributing guide", "LOW"), ("security_policy", "a security policy", "LOW")):
            if not hygiene.get(key):
                add("Documentation" if key in {"license", "readme", "contributing", "security_policy"} else "Quality", severity, f"The repository has no {label.removeprefix('a ')}", "No matching file was found in the source tree. GitHub may show one that belongs to the whole organization." if key in {"contributing", "security_policy"} else "No matching file was found in the source tree.", f"Add {label}.", [])
        cycles = profile.get("cycles") or []
        if cycles:
            edges = [edge for edge in profile.get("edges") or [] if sorted([edge["source"], edge["target"]]) in [sorted(pair) for pair in cycles]]
            add("Structure", "MEDIUM", f"{len(cycles)} pair{'s' if len(cycles) != 1 else ''} of modules import each other", "; ".join(f"{left} and {right}" for left, right in cycles[:4]), "Move the shared code into one place so the dependency goes one way.", [file_ref(repo, example["from"]) for edge in edges for example in edge.get("examples", [])[:1]])
        large = [item for item in profile.get("largest_files") or [] if item["lines"] > 600]
        long = max(len(large), int(profile.get("long_files") or 0))
        if large:
            add("Structure", "LOW", f"{'At least ' if len(large) == 8 and 'long_files' not in profile else ''}{long} source file{'s are' if long != 1 else ' is'} longer than 600 lines, not counting tests, type declarations and generated code", "; ".join(f"{item['path']} ({item['lines']} lines)" for item in large[:4]), "Split these when you next change them.", [file_ref(repo, item["path"]) for item in large])
        hubs = [item for item in profile.get("most_imported") or [] if item["imported_by"] >= 8]
        if hubs:
            add("Structure", "LOW", "Some files are imported from many places", "; ".join(f"{hub_name(item['path'])} (imported by {'at least ' if profile.get('too_large_to_read') or profile.get('limited') else ''}{item['imported_by']} file{'s' if item['imported_by'] != 1 else ''})" for item in hubs[:4]), "Give changes to these files extra review and good tests.", [file_ref(repo, item["path"]) for item in hubs])
        todos = profile.get("todos") or {}
        if todos.get("count"):
            add("Quality", "LOW", f"{todos['count']} TODO, FIXME, XXX or HACK comment{'s' if todos['count'] != 1 else ''} in the source", "; ".join(item["text"] or item["kind"] for item in todos["examples"][:3]), "Turn the ones that matter into issues.", [file_ref(repo, item["path"], item["line"]) for item in todos["examples"]])
        loose = [(manifest["path"], dep["name"]) for manifest in profile.get("manifests") or [] for dep in manifest["dependencies"] if dep["constraint"] == "unbounded"]
        if loose:
            add("Dependencies", "LOW", f"{len(loose)} dependenc{'ies have' if len(loose) != 1 else 'y has'} no upper version limit", ", ".join(name for _, name in loose[:8]), "Pin versions or commit a lock file, so builds are repeatable.", [file_ref(repo, path) for path in dict.fromkeys(path for path, _ in loose)])
        secrets = [item for item in profile.get("secret_findings") or [] if not item.get("in_tests")]
        if secrets:
            add("Security", "HIGH", f"{len(secrets)} file{'s contain' if len(secrets) != 1 else ' contains'} credential-shaped text", "The values are not stored or shown by RepoGuardian.", "Check whether they are real. If so, revoke them first, then remove them.", [file_ref(repo, item["path"], item.get("line")) for item in secrets])

    def stale(model: Any, number: str, kind: str) -> list[dict[str, object]]:
        rows = db.query(model).filter_by(repository_id=repository_id, state="OPEN").order_by(model.updated_at).all()
        return [{"source_type": kind, "source_id": row.id, "github_number": getattr(row, number), "title": row.title, "source_url": row.html_url} for row in rows if row.updated_at and as_utc(row.updated_at) < cutoff]

    for model, number, kind, noun in ((Issue, "github_issue_number", "ISSUE", "issue"), (PullRequest, "github_pr_number", "PULL_REQUEST", "pull request")):
        rows = stale(model, number, kind)
        if rows:
            add("Backlog", "MEDIUM" if len(rows) >= 10 else "LOW", f"{len(rows)} open {noun}{'s have' if len(rows) != 1 else ' has'} had no update for {settings.stale_issue_days} days", "The oldest are listed first.", f"Close, answer or schedule the oldest {noun}s.", rows)
    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    findings.sort(key=lambda item: order[str(item["severity"])])
    dependencies = [{"path": item["path"], "ecosystem": item["ecosystem"], "count": len(item["dependencies"])} for item in profile.get("manifests") or []]
    return {
        "repository_id": repository_id,
        "source_analyzed": bool(profile),
        "findings": findings,
        "dependencies": dependencies,
        "todos": profile.get("todos") or {"count": 0, "examples": []},
        "largest_files": profile.get("largest_files") or [],
        "limitations": [
            *([] if profile else ["The source has not been read yet, so only the backlog was reviewed."]),
            *(["Only part of the source was read because the repository is large."] if profile.get("limited") else []),
            "Dependency versions were not compared with a registry or a vulnerability database.",
        ],
    }
