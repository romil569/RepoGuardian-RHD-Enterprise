"""Pull request risk from the files a PR changes and what imports them.

When the changed files have not been read, the wording of the PR is used instead and
the result says so.
"""

from __future__ import annotations

import re
from collections import Counter
from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import BlastRadiusFinding, CodeSymbolIndex, PRRiskAssessment, PullRequest, Repository
from app.services.source_analysis import EXAMPLE_RE, TEST_RE, language_of, role_for

BASE_RISK = 0.1
# (area, weight, path pattern, wording pattern, plain description)
LOCK_FILE = re.compile(r"(?:^|/)(?:[\w.-]*[.-]lock(?:\.\w+)?|pnpm-lock\.yaml|go\.sum|npm-shrinkwrap\.json)$", re.I)  # written by a tool
AREAS: tuple[tuple[str, float, re.Pattern[str], re.Pattern[str]], ...] = tuple(
    (name, weight, re.compile(path, re.I), re.compile(words, re.I))
    for name, weight, path, words in (
        ("database migration or schema", 0.2, r"(?:^|/)(?:migrations?|alembic|prisma)/|(?:^|/)(?:db|database)/(?:.*/)?schema\.\w+$|\.(?:sql|prisma)$", r"\bmigrat|\bschema\b"),
        ("authentication or permissions", 0.18, r"(?:^|[/_.-])(?:auth(?!ors?\b)\w*|login|session|permissions?|oauth|jwt|acl|rbac)(?:[/_.-]|$)", r"\b(?:o?auth(?:n|z|2)?|authenticat\w*|authoriz\w*|authoris\w*)\b|\blogin\b|\bpermission|\boauth\b"),
        ("security-sensitive code", 0.18, r"(?:^|[/_.-])(?:security|crypto|secrets?|tokens?)(?:[/_.-]|$)", r"\bsecurity\b|\bencrypt|\bsecrets?\b"),
        ("payments", 0.18, r"(?:^|[/_.-])(?:payments?|billing|checkout|invoices?)(?:[/_.-]|$)", r"\bpayment|\bbilling\b"),
        ("CI or deployment", 0.12, r"^\.github/workflows/|(?:^|/)(?:dockerfile[\w.]*|docker-compose[\w.-]*\.ya?ml|vercel\.json)$|\.tf$|(?:^|/)(?:k8s|helm|deploy)/", r"\bdeploy|\bci\b|\bdocker"),
        ("dependency manifest", 0.1, r"(?:^|/)(?:package\.json|requirements[\w.-]*\.txt|pyproject\.toml|go\.mod|cargo\.toml|gemfile|pom\.xml)$", r"\bdependenc|\bbump\b|\bupgrade"),
        ("database access", 0.1, r"(?:^|/)(?:db|database|models?)/", r"\bdatabase\b"),
    )
)
COMPONENT_WORDS = re.compile(r"\b(api|backend|frontend|database|auth|tests?|docs|deployment)\b")


def _load_pr(db: Session, repository_id: int, pr_number: int) -> PullRequest:
    pr = db.query(PullRequest).filter_by(repository_id=repository_id, github_pr_number=pr_number).one_or_none()
    if not pr:
        raise ValueError("Pull request not found")
    return pr


def _paths(pr: PullRequest) -> list[str]:
    return [str(item["path"]) for item in pr.files or [] if item.get("path")]


def dependents_of(repo: Repository | None, paths: list[str]) -> list[str]:
    """Files elsewhere in the repository that import any of the given files."""
    imports = ((repo.profile or {}).get("imports") or {}) if repo else {}
    changed = set(paths)
    return sorted(source for source, targets in imports.items() if source not in changed and changed & set(targets))


def _pr_evidence(pr: PullRequest) -> dict[str, object]:
    return {"source_type": "pull_request", "source_id": pr.id, "github_number": pr.github_pr_number, "title": pr.title, "url": pr.html_url, "source_url": pr.html_url}


def _factors(pr: PullRequest, repo: Repository | None) -> tuple[list[dict[str, object]], list[str]]:
    paths = _paths(pr)
    factors: list[dict[str, object]] = []
    if pr.files is None:
        # The title only. Descriptions quote release notes, checklists and "Co-authored-by" lines, which say nothing about the change.
        text = pr.title
        factors += [{"reason": f"mentions {name}", "weight": round(weight * 0.75, 3), "basis": "wording"} for name, weight, _, words in AREAS if words.search(text)]
        return factors, []
    for name, weight, pattern, _ in AREAS:
        matched = [path for path in paths if pattern.search(path) and not TEST_RE.search(path) and not EXAMPLE_RE.search(path)]
        if matched:
            factors.append({"reason": f"changes {name}", "weight": weight, "basis": "files", "files": matched[:5]})
    # GitHub lists at most 300 files here, so a longer change is only known to be that large.
    size = f"{'at least ' if len(paths) >= 300 else ''}{sum(int(item.get('additions') or 0) + int(item.get('deletions') or 0) for item in pr.files)} lines in {len(paths)}{' or more' if len(paths) >= 300 else ''} files"
    lines = sum(int(item.get("additions") or 0) + int(item.get("deletions") or 0) for item in pr.files if not LOCK_FILE.search(str(item.get("path"))))
    if lines > 1000 or len(paths) > 40:
        factors.append({"reason": f"very large change ({size})", "weight": 0.25, "basis": "size"})
    elif lines > 300 or (len(paths) > 15 and lines > 100):
        factors.append({"reason": f"large change ({size})", "weight": 0.12, "basis": "size"})
    code = [path for path in paths if language_of(path) and not TEST_RE.search(path)]
    if code and not any(TEST_RE.search(path) for path in paths):
        factors.append({"reason": "changes code without changing any test", "weight": 0.12, "basis": "files"})
    if any(item.get("status") == "removed" and language_of(str(item.get("path"))) and not TEST_RE.search(str(item.get("path"))) for item in pr.files):
        factors.append({"reason": "deletes source files", "weight": 0.08, "basis": "files"})
    dependents = dependents_of(repo, code)
    if dependents:
        factors.append({"reason": f"{len(dependents)} other file{'s import' if len(dependents) != 1 else ' imports'} the changed code", "weight": round(min(0.04 * len(dependents), 0.2), 3), "basis": "imports", "files": dependents[:5]})
    return factors, dependents


def _reviewers(db: Session, pr: PullRequest) -> list[str]:
    """People who authored earlier PRs touching the same files. Never the PR's own author."""
    paths = set(_paths(pr))
    if not paths:
        return []
    overlap: Counter[str] = Counter()
    for other in db.query(PullRequest).filter(PullRequest.repository_id == pr.repository_id, PullRequest.id != pr.id):
        if other.author and other.author != pr.author and not other.author.endswith("[bot]"):
            overlap[other.author] += len(paths & set(_paths(other)))
    return [name for name, count in overlap.most_common(3) if count]


def assess_pr_risk(db: Session, repository_id: int, pr_number: int, persist: bool = True) -> dict[str, object]:
    pr = _load_pr(db, repository_id, pr_number)
    repo = db.get(Repository, repository_id)
    factors, dependents = _factors(pr, repo)
    score = min(0.95, BASE_RISK + sum(float(item["weight"]) for item in factors))
    paths = _paths(pr)
    limitations = ["Risk adds up fixed weights for the factors listed. It is not a trained prediction."]
    if pr.files is None:
        limitations.append("The changed files have not been read, so this is based on the title only.")
    elif not (repo and (repo.profile or {}).get("imports")):
        limitations.append("The source has not been analyzed, so files that depend on this change are unknown.")
    result = {
        "repository_id": repository_id,
        "pull_request_id": pr.id,
        "github_pr_number": pr.github_pr_number,
        "title": pr.title,
        "url": pr.html_url,
        "state": pr.state,
        "author": pr.author,
        "risk_level": "HIGH" if score >= 0.6 else "MEDIUM" if score >= 0.35 else "LOW",
        "risk_score": round(score, 4),
        "basis": "wording_only" if pr.files is None else "changed_files",
        "factors": factors or [{"reason": "no known risk pattern matched", "weight": 0.0, "basis": "none"}],
        "changed_files": [dict(item) for item in (pr.files or [])[:60]],
        "changed_file_count": len(paths) if pr.files is not None else None,
        "dependent_files": dependents[:20],
        "recommended_reviewers": _reviewers(db, pr),
        "test_recommendations": recommend_tests(pr.title, pr.body or "", paths),
        "evidence_refs": [_pr_evidence(pr)],
        "limitations": limitations,
        "status": "DETERMINISTIC_EVIDENCE_GROUNDED",
    }
    if persist:
        columns = ("repository_id", "pull_request_id", "github_pr_number", "risk_level", "risk_score", "factors", "recommended_reviewers", "test_recommendations", "evidence_refs")
        for last in (False, True):
            row = db.query(PRRiskAssessment).filter_by(repository_id=repository_id, pull_request_id=result["pull_request_id"]).one_or_none() or PRRiskAssessment()
            for key in columns:
                setattr(row, key, result[key])
            row.created_at = datetime.now(UTC)
            db.add(row)
            try:
                db.commit()
                break
            except IntegrityError:  # a second tab saved the same pull request a moment earlier, so update that row
                db.rollback()
                if last:
                    raise
    return result


def open_pr_risks(db: Session, repository_id: int, limit: int | None = None) -> list[dict[str, object]]:
    rows = db.query(PullRequest).filter_by(repository_id=repository_id, state="OPEN").order_by(PullRequest.updated_at.desc().nullslast()).limit(limit)
    return sorted((assess_pr_risk(db, repository_id, row.github_pr_number, persist=False) for row in rows), key=lambda item: (-float(item["risk_score"]), item["basis"] == "wording_only"))


def analyze_blast_radius(db: Session, repository_id: int, pr_number: int, persist: bool = True) -> dict[str, object]:
    pr = _load_pr(db, repository_id, pr_number)
    repo = db.get(Repository, repository_id)
    paths = _paths(pr)
    evidence: list[dict[str, object]] = [_pr_evidence(pr)]
    if pr.files is not None:
        dependents = dependents_of(repo, paths)
        components = sorted({_component(path) for path in [*paths, *dependents]})
        roles = {role_for(path) for path in [*paths, *dependents]}
        evidence += [{"source_type": "file", "file_path": path, "title": path} for path in dependents[:8]]
    else:
        text = f"{pr.title}\n{pr.body or ''}".lower()
        dependents = []
        symbols = _matching_symbols(db, repository_id, text)
        components = sorted({_component(symbol.file_path) for symbol in symbols} | set(COMPONENT_WORDS.findall(text)))
        roles = {role_for(component) for component in components}
        evidence += [{"source_type": "code_symbol", "source_id": item.id, "file_path": item.file_path, "title": item.symbol_name} for item in symbols[:8]]
    sensitive = bool(roles & {"API", "Backend", "Data"}) or "auth" in components
    impact = "HIGH" if sensitive and (len(components) >= 3 or len(dependents) >= 5) else "MEDIUM" if len(components) >= 2 or dependents else "LOW"
    result = {
        "repository_id": repository_id,
        "pull_request_id": pr.id,
        "scope": "pull_request",
        "impact_level": impact,
        "affected_components": components[:8] or ["unknown"],
        "changed_files": paths[:60],
        "dependent_files": dependents[:40],
        "basis": "wording_only" if pr.files is None else "changed_files",
        "evidence_refs": evidence,
        "status": "DETERMINISTIC_EVIDENCE_GROUNDED",
    }
    if persist:
        columns = ("repository_id", "pull_request_id", "scope", "impact_level", "affected_components", "evidence_refs")
        db.query(BlastRadiusFinding).filter_by(repository_id=repository_id, pull_request_id=pr.id).delete()
        db.add(BlastRadiusFinding(**{key: result[key] for key in columns}))
        db.commit()
    return result


def recommend_tests(title: str, body: str, paths: list[str]) -> list[str]:
    text = " ".join(paths).lower() if paths else f"{title} {body}".lower()
    tests = [path for path in paths if TEST_RE.search(path)]
    rows = []
    if tests:
        rows.append(f"Run the tests this PR changes: {', '.join(tests[:3])}.")
    if re.search(r"\bapi\b|/api/|routes?|backend|server", text):
        rows.append("Run the backend and API tests for the affected routes.")
    if re.search(r"frontend|\.tsx|\.vue|components?/|\bui\b", text):
        rows.append("Run the frontend type check, build and browser tests.")
    if re.search(r"migrat|schema|alembic|\.sql", text):
        rows.append("Run the migration forwards and backwards on a disposable copy of the database.")
    if re.search(r"auth|permission|token|secret|session", text):
        rows.append("Test that people without access are still refused.")
    if paths and not tests and any(language_of(path) for path in paths):
        rows.append("Add a test that covers the changed behaviour. This PR changes none.")
    return rows or ["Run the repository's normal test suite."]


def _component(path: str) -> str:
    return path.split("/", 1)[0] if "/" in path else "root"


def _matching_symbols(db: Session, repository_id: int, text: str) -> list[CodeSymbolIndex]:
    tokens = {token for token in re.findall(r"[a-z_][a-z0-9_]{3,}", text)}
    rows = db.query(CodeSymbolIndex).filter_by(repository_id=repository_id).limit(1000)
    return [row for row in rows if tokens & set(re.findall(r"[a-z0-9]{4,}", f"{row.file_path} {row.symbol_name}".lower()))][:20]
