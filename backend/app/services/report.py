"""The report of one analysis: labelled statements with their sources, saved so that it can be reopened.

Every statement carries one label. A `fact` is only what GitHub or a file shows directly, so anybody can
check it by opening the source. An `interpretation` is a judgment made by fixed rules, and a `hypothesis`
is a guess that needs checking. Both are shown as "possible". `unknown` says what was not looked at.
Statements with too little behind them are left out and counted, not shown.
"""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime
from itertools import combinations
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Issue, PullRequest, Release, Repository, SavedReport
from app.github.client import FULL_NAME_RE
from app.services.advanced_intelligence import repository_health
from app.services.answers import AnswerBuilder, _coverage_gaps, _percent, count, day, words
from app.services.assessments import file_ref, maintenance_review, release_readiness
from app.services.evidence import verify_evidence_source
from app.services.issue_analysis import as_utc
from app.services.pr_intelligence import open_pr_risks
from app.services.rhd import top_actions
from app.services.security_intelligence import without_secrets
from app.services.source_analysis import TEST_RE
from app.services.triage import duplicate_clusters, open_triage, triage_repository

SCHEMA = "repoguardian-report/1"
FACT, INTERPRETATION, HYPOTHESIS, UNKNOWN = "fact", "interpretation", "hypothesis", "unknown"
POSSIBLE = (INTERPRETATION, HYPOTHESIS)
MAX_ROWS = 8
SECTIONS = {
    "overview": "Overview", "health": "Health", "priorities": "What to do first", "incomplete": "Reports that lack details", "duplicates": "Possible duplicates", "pull_requests": "Pull request risks",
    "release": "Release", "security": "Security signals", "files": "Problems in files", "unknown": "What is not known",
}


class ReportError(ValueError):
    """The message is written for the person who imports the file."""


class ReportBuilder:
    def __init__(self, repo: Repository) -> None:
        self.repo = repo
        self.repo_ref = {"source_type": "REPOSITORY", "source_id": repo.id, "title": repo.full_name, "source_url": repo.html_url}
        self._sources = AnswerBuilder()
        self.rows: dict[str, list[dict[str, Any]]] = {key: [] for key in SECTIONS}
        self.notes: dict[str, str] = {}
        self.not_listed: dict[str, int] = {}
        self.left_out: dict[str, int] = {}

    def page(self, title: str, path: str) -> dict[str, Any]:
        return self.repo_ref | {"title": title, "source_url": f"{self.repo.html_url}/{path}"}

    def add(self, section: str, label: str, text: str, *refs: dict[str, Any]) -> None:
        rows = self.rows[section]
        if len(rows) >= MAX_ROWS and section != "unknown":
            self.not_listed[section] = self.not_listed.get(section, 0) + 1
            return
        sources = [] if label == UNKNOWN else [self._sources.cite(ref) for ref in (refs or (self.repo_ref,))]
        rows.append({"id": f"{section}-{len(rows) + 1}", "label": label, "text": without_secrets(text), "sources": sources})

    def omit(self, reason: str, number: int = 1) -> None:
        if number:
            self.left_out[reason] = self.left_out.get(reason, 0) + number

    def result(self, now: datetime) -> dict[str, Any]:
        statements = [row for rows in self.rows.values() for row in rows]
        counts = {label: sum(row["label"] == label for row in statements) for label in (FACT, INTERPRETATION, HYPOTHESIS, UNKNOWN)}
        fields = ("id", "source_type", "source_id", "github_number", "title", "source_url", "file_path", "start_line")
        return {
            "schema": SCHEMA,
            "repository": {"full_name": self.repo.full_name, "url": self.repo.html_url, "private": self.repo.is_private is not False},
            "created_at": now.isoformat(),
            "synced_at": moment.isoformat() if (moment := as_utc(self.repo.last_synced_at)) else None,
            "commit": (self.repo.profile or {}).get("head_sha"),
            "counts": counts | {"possible": counts[INTERPRETATION] + counts[HYPOTHESIS], "left_out": sum(self.left_out.values())},
            "left_out": [{"reason": reason, "count": number} for reason, number in self.left_out.items()],
            "sections": [{"key": key, "title": title, "note": self.notes.get(key), "statements": self.rows[key], "not_listed": self.not_listed.get(key, 0)} for key, title in SECTIONS.items()],
            "sources": [{field: source.get(field) for field in fields} | {"title": without_secrets(str(source.get("title") or ""))} for source in self._sources.sources],
        }


# Wording that a report states about an issue or a pull request, where the shared rules use a broader phrase.
REASONS = {"affects users": "looks like a bug"}
DOCS_TITLE = re.compile(r"^docs?\b|\btypos?\b", re.I)
DOCS_PATH = re.compile(r"\.(?:md|rst|txt|adoc)$|^docs?/", re.I)
REQUEST = re.compile(r"^\W*(?:feature|request|proposal|enhancement)\b|\bfeature request\b|\?\s*$", re.I)  # asks for something new, or asks a question
DECORATION = re.compile(r"[*=~#_-]{4,}|[*`]")


def _weak_risk(item: dict[str, Any]) -> str | None:
    """Missing tests and many importers describe most small changes, so alone they are no reason to warn."""
    if item["basis"] == "wording_only":
        return "pull request risk judged from the title only"
    if DOCS_TITLE.search(str(item["title"])) and not any(factor["basis"] == "size" for factor in item["factors"]):
        return "pull request risk of a change to documentation"
    if item["changed_files"] and all(TEST_RE.search(str(row["path"])) or DOCS_PATH.search(str(row["path"])) for row in item["changed_files"]) and len(item["changed_files"]) == item["changed_file_count"]:
        return "pull request risk of a change to tests or documentation only"
    if not any(factor["basis"] == "size" or str(factor["reason"]).startswith("changes ") and "without changing any test" not in factor["reason"] for factor in item["factors"]):
        return "pull request risk that rests only on missing tests or on how many files import the code"
    return None


def _reason(factor: dict[str, Any]) -> str:
    """Name a file, so that the reader can check the reason."""
    named = factor.get("basis") == "files" and factor.get("files")
    return f"{factor['reason']} ({factor['files'][0]})" if named else str(factor["reason"])


def _weak_security(item: Any) -> bool:
    """The word alone, in the text of an issue that is about something else."""
    return item.security["signals"] == ["GENERAL_SECURITY_WORDING"] and not re.search(r"security|vulnerab", item.title, re.I)


def _overview(db: Session, out: ReportBuilder) -> None:
    repo, profile = out.repo, out.repo.profile or {}
    if repo.description:
        out.add("overview", FACT, f"GitHub describes it as \"{repo.description.rstrip('.')}\".")
    summary = profile.get("summary")
    opening = " ".join(DECORATION.sub(" ", summary["text"]).split()) if summary and summary.get("names_project", True) else ""
    if len(re.findall(r" [·•|] ", opening)) >= 2:
        opening = ""  # a row of links, not a description
    if opening and opening.strip(" .").lower() != (repo.description or "").strip(" .").lower():
        out.add("overview", FACT, f"The README says: \"{opening}\"", file_ref(repo, summary["path"], summary["line"]))
    if languages := profile.get("languages"):
        total = sum(item["bytes"] for item in languages) or 1
        out.add("overview", FACT, "By size, the program files that were read are " + ", ".join(f"{item['name']} ({_percent(item['bytes'] / total)})" for item in languages[:4]) + ".")
    if entries := profile.get("entry_points"):
        nearest = min(path.count("/") for path in entries)
        entries = [path for path in entries if path.count("/") == nearest][:2]
        out.add("overview", INTERPRETATION, "Going by the file name, reading can start at " + " or ".join(entries) + ".", *[file_ref(repo, path) for path in entries])


PARTS = {"backlog": "issues closed", "staleness": "issues kept fresh", "priority_risk": "free of urgent issues", "duplicate_burden": "free of duplicates", "response": "reply speed", "pr_flow": "pull requests kept fresh", "hygiene": "project files in place"}


def _health(db: Session, out: ReportBuilder) -> None:
    repo, health = out.repo, repository_health(db, out.repo.id)
    signals, coverage = health["signals"], (out.repo.sync_state or {}).get("coverage") or {}
    for kind, noun, page, opened, stale in (("issues", "issue", "issues", "open_issue_count", "stale_issue_count"), ("pull_requests", "pull request", "pulls", "open_pr_count", "stale_pr_count")):
        if (repo.sync_state or {}).get(f"{kind}_disabled"):
            continue  # "0 open issues" would sound like good news
        number = int(signals[opened])
        partial = "at least " if (coverage.get(kind) or {}).get("open_limit_reached") else ""
        out.add("health", FACT, f"There {'is' if number == 1 else 'are'} {partial}{count(number, f'open {noun}')}.", out.page(f"Open {noun}s", page))
        if signals[stale]:
            out.add("health", FACT, f"{signals[stale]} of them had no update in the {settings.stale_issue_days} days before this report.", out.page(f"Open {noun}s, oldest update first", f"{page}?q=is%3Aopen+is%3A{'issue' if kind == 'issues' else 'pr'}+sort%3Aupdated-asc"))
    if hygiene := (repo.profile or {}).get("hygiene"):
        names = {"readme": "a README", "license": "a license", "tests": "tests", "ci": "a CI workflow", "contributing": "a contributing guide", "security_policy": "a security policy", "changelog": "a changelog"}
        present = [key for key in names if hygiene.get(key)]
        if present:
            out.add("health", FACT, f"The source has {', '.join(names[key] for key in present)}.", *[file_ref(repo, str(hygiene[key])) for key in present])
        if missing := [names[key] for key in names if key not in present]:
            out.add("health", INTERPRETATION, f"No file for {', '.join(name.removeprefix('a ') for name in missing)} was found in the usual places. It may exist under another name, or the organization may share one from another repository.", out.page("Files", f"tree/{(repo.profile or {}).get('head_sha') or repo.default_branch}"))
    if health["overall_score"] is not None:
        weakest = min(health["dimension_scores"].items(), key=lambda item: item[1])
        out.add("health", INTERPRETATION, f"Overall health is {words(health['health_state'])}, {health['overall_score']} out of 100. The weakest part is \"{PARTS[weakest[0]]}\", {weakest[1]} out of 100. The score is a plain average of fixed checks.")
    if health["not_measured"]:
        out.add("unknown", UNKNOWN, "Not measured, because there is no data: " + ", ".join(PARTS[item] for item in health["not_measured"]) + ".")


def _priorities(db: Session, out: ReportBuilder) -> list[dict[str, Any]]:
    """Everything urgent, or the first three. An entry whose reason is too weak for its own section is not a priority either."""
    weak = {item.number for item in open_triage(db, out.repo.id) if _weak_security(item)}
    weak |= {int(item["github_pr_number"]) for item in open_pr_risks(db, out.repo.id) if _weak_risk(item)}
    weak |= {row.github_pr_number for row in db.query(PullRequest).filter_by(repository_id=out.repo.id, state="OPEN", is_draft=True)}  # not ready for a review yet
    alike = {source["github_number"] for source in out._sources.sources if any(source["id"] in row["sources"] for row in out.rows["duplicates"])}
    ranked = []
    for item in top_actions(db, out.repo.id, 25):
        reasons = [REASONS.get(reason, reason) for reason in str(item["reason"]).split(", ")]
        if "similar reports exist" in reasons and item["affected"]["number"] not in alike:
            reasons.remove("similar reports exist")
            if item["priority"] == "MEDIUM":
                continue
        reasons = [reason for reason in reasons if reason != "missing details"]  # lowers the priority, so it is no reason for it
        if item["affected"]["type"] != "pull_request" and REQUEST.search(str(item["affected"]["title"])):
            continue
        if item["priority"] == "LOW" or not reasons or (item["priority"] == "MEDIUM" and reasons == ["looks like a bug"]):
            continue  # true of most open issues
        if item["affected"]["number"] not in weak:
            ranked.append(item | {"reason": ", ".join(reasons)})
    ranked = ranked[:5]
    actions = [item for index, item in enumerate(ranked) if index < 3 or item["priority"] in {"HIGH", "CRITICAL"}]
    recommendations = []
    for item in actions:
        affected = item["affected"]
        kind = "PR" if affected["type"] == "pull_request" else "Issue"
        out.add("priorities", INTERPRETATION, f"{kind} #{affected['number']} \"{affected['title']}\" is {item['priority'].lower()} priority: {item['reason']}.", item["evidence"][0])
        recommendations.append({"text": f"{kind} #{affected['number']}: {item['recommended_human_action']}", "because": out.rows["priorities"][-1]["id"]})
    if not actions:
        out.notes["priorities"] = "Nothing in the open issues and pull requests stands out as urgent."
    return recommendations


def _incomplete(db: Session, out: ReportBuilder) -> None:
    rows = [item for item in open_triage(db, out.repo.id) if item.decision == "NEEDS_INFORMATION"]
    bodies = dict(db.query(Issue.id, Issue.body).filter(Issue.id.in_([item.issue_id for item in rows])).all())
    for item in sorted(rows, key=lambda row: not row.completeness.get("waiting_label")):
        if label := item.completeness.get("waiting_label"):
            out.add("incomplete", FACT, f"Issue #{item.number} \"{item.title}\" carries the label \"{label}\".", item.evidence())
        elif item.category != "BUG" or REQUEST.search(item.title) or re.search(r"#\d+", bodies[item.issue_id] or ""):
            out.omit("missing details in a short issue that is not clearly a bug report")
        else:
            out.add("incomplete", INTERPRETATION, f"Issue #{item.number} \"{item.title}\" seems to lack: {', '.join(item.completeness['missing_information'])}.", item.evidence())
    if not out.rows["incomplete"]:
        out.notes["incomplete"] = "No open issue clearly lacks key details."


def _duplicates(db: Session, out: ReportBuilder) -> None:
    clusters: list[dict[str, Any]] = duplicate_clusters(db, out.repo.id, limit=1000)
    triage = triage_repository(db, out.repo.id)
    authors = dict(db.query(Issue.id, Issue.author).filter_by(repository_id=out.repo.id).all())
    for cluster in clusters:
        members: Any = cluster["members"]
        inside = {item["source_id"] for item in members}
        links: list[Any] = [link for number in inside for link in list(triage[number].duplicates["duplicate_candidates"]) if link["candidate_issue_id"] in inside]  # type: ignore[call-overload]
        # Reports about the same function share its name. The rest of the text or the whole title has to agree as well.
        if not any((link["semantic_similarity"] >= 0.5 and link["final_duplicate_score"] >= 0.7) or link["keyword_overlap"] >= 0.7 for link in links):
            out.omit("possible duplicates that share only a few words")
            continue
        # Somebody who files two reports with different titles sees two problems.
        same_person = all(authors[one["source_id"]] == authors[two["source_id"]] and one["title"].strip().lower() != two["title"].strip().lower() for one, two in combinations(members, 2))
        if same_person and authors[members[0]["source_id"]]:
            out.omit("similar issues that one person reported as separate problems")
            continue
        out.add("duplicates", HYPOTHESIS, f"{', '.join('#' + str(item['number']) for item in members)} may describe the same problem: " + "; ".join(f"\"{item['title']}\"" for item in members[:3]) + ".", *members[:4])
    if not out.rows["duplicates"]:
        out.notes["duplicates"] = "No open issues look like duplicates of each other."


def _pull_requests(db: Session, out: ReportBuilder) -> None:
    risks = open_pr_risks(db, out.repo.id)
    raised = [item for item in risks if item["risk_level"] != "LOW"]
    for item in raised:
        if reason := _weak_risk(item):
            out.omit(reason)
            continue
        out.add("pull_requests", INTERPRETATION, f"PR #{item['github_pr_number']} \"{item['title']}\" deserves a careful review: {'; '.join(map(_reason, item['factors'][:3]))}.", {**item["evidence_refs"][0], "source_type": "PULL_REQUEST"})
    if unread := sum(item["basis"] == "wording_only" for item in risks):
        out.add("unknown", UNKNOWN, f"The changed files of {count(unread, 'open pull request')} were not read, so their risk is not known.")
    if not out.rows["pull_requests"]:
        out.notes["pull_requests"] = "No open pull request that was read clearly matches a risk pattern." if risks else "There are no open pull requests."


def _release(db: Session, out: ReportBuilder) -> None:
    readiness = release_readiness(db, out.repo.id)
    if latest := readiness["latest_release"]:
        since = readiness["since_last_release"]
        ref = {"source_type": "RELEASE", "title": latest["tag"], "source_url": latest["url"]}
        out.add("release", FACT, f"The most recent release by date is {latest['tag']}, published {day(latest['published_at'])}.", ref)
        out.add("release", FACT, f"{'At least ' if since['commits_capped'] else ''}{count(since['commits'], 'commit')} on {out.repo.default_branch} {'was' if since['commits'] == 1 else 'were'} written after that release.", out.page(f"Commits on {out.repo.default_branch}", f"commits/{out.repo.default_branch}"))
        if since["merged_pull_requests"]:
            out.add("release", FACT, f"{'At least ' if since['merged_capped'] else ''}{count(since['merged_pull_requests'], 'pull request')} {'was' if since['merged_pull_requests'] == 1 else 'were'} merged after that release.", out.page("Merged pull requests", "pulls?q=is%3Apr+is%3Amerged+sort%3Aupdated-desc"))
    else:
        out.add("release", FACT, "It has no published GitHub releases.", out.page("Releases", "releases"))
    for item in open_triage(db, out.repo.id):
        if item.release["regression_state"] != "NO_RELEASE_CORRELATION" and item.category in {"BUG", "PERFORMANCE", "SECURITY_RELATED"} and not REQUEST.search(item.title):
            out.add("release", HYPOTHESIS, f"Issue #{item.number} \"{item.title}\" may be about something that worked before or that came with a release.", item.evidence())
    out.add("unknown", UNKNOWN, "Whether the latest build and its tests pass. CI results were not read.")


def _security(db: Session, out: ReportBuilder) -> None:
    flagged = [item for item in open_triage(db, out.repo.id) if item.security["security_state"] != "LOW_SECURITY_SIGNAL"]
    out.omit("security wording in an issue that is about something else", sum(map(_weak_security, flagged)))
    flagged = [item for item in flagged if not _weak_security(item)]
    for item in sorted(flagged, key=lambda row: -float(str(row.security["confidence"]))):
        codes: Any = item.security["signals"]
        why = ", ".join(words(code).replace("cve", "CVE").replace("rce", "RCE") for code in codes)
        out.add("security", INTERPRETATION, f"Issue #{item.number} \"{item.title}\" may be about security ({why}).", item.evidence())
    profile = out.repo.profile or {}
    for item in [row for row in profile.get("secret_findings") or [] if not row.get("in_tests")]:
        out.add("security", INTERPRETATION, f"{item['path']} looks sensitive ({words(item['type'])}). The value is hidden.", file_ref(out.repo, item["path"], item.get("line")))
    if not out.rows["security"]:
        out.notes["security"] = "No open issue or file matched the security rules. That does not prove that the code is safe."
    out.add("unknown", UNKNOWN, "Whether the code or its dependencies have known vulnerabilities. No vulnerability database was used.")


def _files(db: Session, out: ReportBuilder) -> None:
    for item in maintenance_review(db, out.repo.id)["findings"]:
        if item["area"] == "Structure" or "comment" in str(item["title"]):
            title = str(item["title"]).replace("of modules import each other", "of directories have files that import each other").replace("in the source", "in the program files that were read")
            # Counting imports needs guesses about how a project resolves names, so it is not called a fact.
            out.add("files", INTERPRETATION if title.startswith("Some files are imported") else FACT, f"{title}: {str(item['detail']).rstrip('.')}.", *item["evidence"][:4])
    loose: dict[str, str] = {}
    for manifest in (out.repo.profile or {}).get("manifests") or []:
        for item in manifest["dependencies"]:
            if item["constraint"] == "unbounded" and item["name"].lower() != out.repo.name.lower():
                loose.setdefault(item["name"].lower(), manifest["path"])
    if loose:
        names = sorted(loose)
        out.add("files", FACT, f"{count(len(names), 'dependency').replace('dependencys', 'dependencies')}, development tools included, {'has' if len(names) == 1 else 'have'} no upper version limit: {', '.join(names[:8])}{' and more' if len(names) > 8 else ''}.", *[file_ref(out.repo, path) for path in dict.fromkeys(loose.values())])
    if not out.repo.profile:
        out.add("unknown", UNKNOWN, "What is in the source files. They were not read.")
    elif not out.rows["files"]:
        out.notes["files"] = "The checks that ran found no problems in the files."


def build_report(db: Session, repository_id: int, now: datetime | None = None) -> dict[str, Any]:
    repo = db.get(Repository, repository_id)
    if not repo:
        raise ValueError("Repository not found")
    out = ReportBuilder(repo)
    _overview(db, out)
    _health(db, out)
    _duplicates(db, out)
    recommendations = _priorities(db, out)
    for section in (_incomplete, _pull_requests, _release, _security, _files):
        section(db, out)
    gaps = AnswerBuilder()
    _coverage_gaps(repo, gaps)
    for text in gaps.unknowns:
        out.add("unknown", UNKNOWN, text)
    out.add("unknown", UNKNOWN, "The root cause of any issue. Nothing was run or reproduced.")
    return out.result(now or datetime.now(UTC)) | {"recommendations": recommendations}


def missing_sources(db: Session, repository_id: int, report: dict[str, Any]) -> list[dict[str, Any]]:
    """Statements must cite records that exist. File and page links are built from the data that was read."""
    checked = {"ISSUE": Issue, "PULL_REQUEST": PullRequest, "RELEASE": Release}
    return [source for source in report["sources"] if source["source_type"] in checked and source["source_id"] and not verify_evidence_source(db, repository_id, source["source_type"], int(source["source_id"]))]


# --- Saved reports ---


def save_report(db: Session, repo: Repository) -> SavedReport:
    """Keep this report as it is now. The caller commits, so a retried step cannot save it twice."""
    report = build_report(db, repo.id)
    if missing := missing_sources(db, repo.id, report):
        raise RuntimeError(f"{len(missing)} cited sources do not exist in the synced data")
    row = SavedReport(id=str(uuid.uuid4()), repository_id=repo.id, full_name=repo.full_name, origin="scan", content=report, created_at=datetime.fromisoformat(report["created_at"]))
    db.add(row)
    return row


def summary(row: SavedReport) -> dict[str, Any]:
    content = row.content
    return {
        "id": row.id, "repository_id": row.repository_id, "full_name": row.full_name, "origin": row.origin, "created_at": content["created_at"], "imported_at": row.created_at if row.origin == "import" else None,
        "counts": content["counts"], "first": next((part["statements"][0]["text"] for part in content["sections"] if part["key"] == "priorities" and part["statements"]), None),
    }


class _Strict(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True)


class _Statement(_Strict):
    id: str = Field(pattern=r"^[a-z_]{1,20}-\d{1,4}$")
    label: Literal["fact", "interpretation", "hypothesis", "unknown"]
    text: str = Field(min_length=1, max_length=4000)
    sources: list[int] = Field(max_length=20)


class _Section(_Strict):
    key: str
    note: str | None = Field(default=None, max_length=1000)
    statements: list[_Statement] = Field(max_length=200)
    not_listed: int = Field(default=0, ge=0)


class _Source(_Strict):
    id: int
    source_type: str = Field(pattern=r"^[A-Z_]{1,30}$")
    github_number: int | None = None
    title: str = Field(max_length=2000)
    source_url: str | None = Field(default=None, max_length=3000)
    file_path: str | None = Field(default=None, max_length=2000)
    start_line: int | None = None


class _LeftOut(_Strict):
    reason: str = Field(max_length=300)
    count: int = Field(ge=0)


class _Repository(_Strict):
    full_name: str
    private: bool = True


class _Recommendation(_Strict):
    text: str = Field(max_length=2000)
    because: str = Field(max_length=40)


class _Report(_Strict):
    repository: _Repository
    created_at: str = Field(max_length=40)
    synced_at: str | None = Field(default=None, max_length=40)
    commit: str | None = Field(default=None, pattern=r"^[0-9a-f]{7,64}$")
    left_out: list[_LeftOut] = Field(max_length=50)
    sections: list[_Section] = Field(max_length=len(SECTIONS))
    sources: list[_Source] = Field(max_length=2000)
    recommendations: list[_Recommendation] = Field(max_length=50)


def _moment(value: str | None) -> str | None:
    if value is None:
        return None
    try:
        parsed = as_utc(datetime.fromisoformat(value))
    except ValueError as exc:
        raise ReportError("This report has a date that cannot be read.") from exc
    return parsed.isoformat() if parsed else None


def _clean(value: Any) -> Any:
    """Hide credentials and drop control characters. The text itself is shown as plain text only."""
    if isinstance(value, str):
        return without_secrets(re.sub(r"[\x00-\x08\x0b-\x1f\x7f\u202a-\u202e\u2066-\u2069]", "", value))
    if isinstance(value, dict):
        return {key: _clean(item) for key, item in value.items()}
    return [_clean(item) for item in value] if isinstance(value, list) else value


def import_report(db: Session, data: Any) -> SavedReport:
    """Store a report made by another RepoGuardian. It is somebody else's file, so nothing in it is trusted."""
    if not isinstance(data, dict) or not str(data.get("schema", "")).startswith("repoguardian-report/"):
        raise ReportError("This file is not a RepoGuardian report. Choose a .json file that was exported from the History page.")
    if data["schema"] != SCHEMA:
        raise ReportError("This report was made by a different version of RepoGuardian, and this version cannot read it.")
    try:
        report = _Report.model_validate(data).model_dump()
    except ValidationError as exc:
        place = ".".join(str(part) for part in exc.errors()[0]["loc"])
        raise ReportError(f"This report is damaged or was changed. The problem is at: {place[:100]}.") from exc
    name = report["repository"]["full_name"]
    keys = [part["key"] for part in report["sections"]]
    known = {source["id"] for source in report["sources"]}
    statements = [row for part in report["sections"] for row in part["statements"]]
    if not FULL_NAME_RE.match(name) or len(set(keys)) != len(keys) or not set(keys) <= set(SECTIONS) or any(not set(row["sources"]) <= known for row in statements):
        raise ReportError("This report is damaged or was changed. Its sections or sources do not fit together.")
    home = f"https://github.com/{name}"
    for source in report["sources"]:
        url = source["source_url"] or ""
        # Only links into the repository that the report is about. Everything else becomes plain text.
        source["source_url"] = url if url.lower() == home.lower() or url.lower().startswith(f"{home}/".lower()) else None
    report = _clean(report)
    report["repository"]["url"] = home
    report["created_at"], report["synced_at"] = _moment(report["created_at"]), _moment(report["synced_at"])
    for part in report["sections"]:
        part["title"] = SECTIONS[part["key"]]
    counts = {label: sum(row["label"] == label for row in statements) for label in (FACT, *POSSIBLE, UNKNOWN)}
    report["counts"] = counts | {"possible": counts[INTERPRETATION] + counts[HYPOTHESIS], "left_out": sum(item["count"] for item in report["left_out"])}
    row = SavedReport(id=str(uuid.uuid4()), repository_id=None, full_name=name, origin="import", content={"schema": SCHEMA} | report, created_at=datetime.now(UTC))
    db.add(row)
    return row


# --- Markdown ---


def _escape(text: object) -> str:
    """Repository text is quoted into the report, so its Markdown must not take effect."""
    value = " ".join(str(text).split())
    for character in "\\`*_[]|#!":
        value = value.replace(character, f"\\{character}")
    return value.replace("<", "&lt;").replace(">", "&gt;")


def _link(source: dict[str, Any]) -> str:
    label = source["file_path"] or (f"#{source['github_number']}" if source["github_number"] else source["title"])
    url = str(source["source_url"] or "")
    return f"[{_escape(label)}]({url.replace(' ', '%20').replace('(', '%28').replace(')', '%29')})" if url.startswith("https://") else _escape(label)


def to_markdown(report: dict[str, Any]) -> str:
    sources = {source["id"]: source for source in report["sources"]}
    counts = report["counts"]
    lines = [
        f"# RepoGuardian report: {report['repository']['full_name']}", "",
        f"Created {report['created_at'][:16].replace('T', ' ')} UTC. Written by fixed rules, not a language model. Check the linked sources before acting.", "",
        f"{count(counts['fact'], 'fact')}, {count(counts['possible'], 'possible statement')}, {count(counts['left_out'], 'weak statement')} left out. A fact can be checked by opening its source. An interpretation or a hypothesis can be wrong.",
    ]
    for part in report["sections"]:
        lines += ["", f"## {part['title']}", ""]
        for row in part["statements"]:
            links = ", ".join(_link(sources[number]) for number in row["sources"][:4])
            lines.append(f"- **{row['label'].capitalize()}:** {_escape(row['text'])}{f' ({links})' if links else ''}")
        if part["note"]:
            lines.append(_escape(part["note"]))
        elif not part["statements"]:
            lines.append("Nothing to report.")
        if part["not_listed"]:
            lines.append(f"- {part['not_listed']} more are not listed here.")
        if part["key"] == "priorities" and report["recommendations"]:
            lines += ["", "Next steps:", "", *[f"{index}. {_escape(item['text'])}" for index, item in enumerate(report["recommendations"], start=1)]]
    return "\n".join([*lines, ""])
