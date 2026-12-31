#!/usr/bin/env python3
"""Collect read-only evidence about one GitHub repository into evidence.json.

Standalone: Python 3.9+ standard library only. Every request is a GET to
api.github.com. If the GitHub CLI is installed and signed in, requests go
through `gh api`, so this script never sees or stores a credential. Otherwise
it reads public repositories anonymously (60 requests per hour per IP).

Text that looks like a credential is replaced before anything is written.

Exit codes: 0 collected (check "coverage"), 2 bad input, 3 not found or no
access, 4 rate limited, 5 network or GitHub failure.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

API = "https://api.github.com"
SCHEMA = "repoguardian-evidence/1"
AGENT = "repoguardian-skill/1.0"
RECENT_DAYS = 30
COMMIT_DAYS = 90
STALE_DAYS, UNANSWERED_DAYS = 90, 14  # same as in analyze.py
BODY_CHARS = 6000
FILE_CHARS = 8000
COMMENT = re.compile(r"<!--.*?-->", re.S)
MAX_PATHS = 20000

MANIFESTS = re.compile(r"^(?:[^/]+/){0,2}(?:package\.json|pyproject\.toml|requirements\.txt|go\.mod|Cargo\.toml|pom\.xml|build\.gradle(?:\.kts)?|Gemfile|composer\.json)$"
                       r"|^\.github/(?:dependabot\.ya?ml|workflows/[^/]+\.ya?ml)$")
KEY_FILES = (
    "README.md", "README.rst", "README", "readme.md", "package.json", "pyproject.toml",
    "requirements.txt", "setup.cfg", "go.mod", "Cargo.toml", "pom.xml", "build.gradle",
    "build.gradle.kts", "Gemfile", "composer.json", "docker-compose.yml", "Dockerfile",
)
SECRET_PATTERNS = (
    ("github_token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})")),
    ("aws_access_key_id", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("slack_token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}")),
    ("provider_secret_key", re.compile(r"\b(?:sk|rk)[-_][A-Za-z0-9_\-]{20,}")),
    ("json_web_token", re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{5,}")),
    ("private_key", re.compile(r"-{5}BEGIN [A-Z ]*PRIVATE KEY-{5}.*?(?:-{5}END [A-Z ]*PRIVATE KEY-{5}|\Z)", re.S)),
    ("url_credentials", re.compile(r"(?<=://)[^\s/:@]+:[^\s/@]+(?=@)")),
    ("url_credentials", re.compile(  # the same, split over joined string literals
        r"""(?<=://)[^\s"'@/]*["'](?:\s*[+\\]?\s*[rfbuRFBU]?["'][^"'\n]*["'])*?\s*[+\\]?\s*[rfbuRFBU]?["'][^"'@\n]*(?=@)""")),
    ("url_credentials", re.compile(  # the same, with variables or calls between the strings
        r"""(?<=://)[^\s"'@/]*["']\s*\+[^\n@]{0,300}["'][^"'@\n]{3,}(?=(?:["']\s*\+\s*f?["'])?@)""")),
    ("quoted_password", re.compile(
        r"""(?i)(?:\b|_)(?:passw(?:or)?d|passphrase|pwd)["']?\s*[:=]\s*["'](?!(?:your|my|some|the|test|example|dummy|fake|user|pass|secret|changeme|x{3}|\*{3}|<|\$|\{|%))[^"'\s]{6,}["']""")),
    ("assigned_secret", re.compile(
        r"(?i)\b(?:api[_-]?key|secret|token|passw(?:or)?d|client[_-]?secret)\b[\"']?\s*[:=]\s*[\"']?"
        r"(?=[A-Za-z0-9_\-/+]*[0-9])(?=[A-Za-z0-9_\-/+]*[A-Za-z])[A-Za-z0-9_\-/+]{16,}")),
)


class CollectError(Exception):
    def __init__(self, message: str, code: int, kind: str) -> None:
        super().__init__(message)
        self.code, self.kind = code, kind


def parse_repository(value: str) -> str:
    """Accept owner/name, an https URL, or an SSH remote. github.com only."""
    text = value.strip()
    ssh = re.fullmatch(r"(?:ssh://)?git@github\.com[:/](.+)", text)
    if ssh:
        text = ssh.group(1)
    elif "://" in text or text.lower().startswith(("github.com/", "www.github.com/")):
        url = urlparse(text if "://" in text else "https://" + text)
        if url.scheme not in ("http", "https") or (url.hostname or "").lower() not in ("github.com", "www.github.com"):
            raise CollectError("Only github.com repositories are supported.", 2, "invalid_input")
        text = url.path
    parts = [part for part in text.split("/") if part]
    if len(parts) < 2 or ("://" not in value and not ssh and "github.com" not in value.lower() and len(parts) != 2):
        raise CollectError("Give a repository as owner/name or https://github.com/owner/name.", 2, "invalid_input")
    owner, name = parts[0], re.sub(r"\.git$", "", parts[1])
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})", owner) or not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", name) or name in (".", ".."):
        raise CollectError("That is not a valid GitHub owner/name.", 2, "invalid_input")
    return f"{owner}/{name}"


class SameHostRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlparse(newurl).hostname != urlparse(req.full_url).hostname:
            raise CollectError("GitHub redirected to an unexpected host.", 5, "failed")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class GitHub:
    def __init__(self, auth: str, max_requests: int | None) -> None:
        self.opener = build_opener(SameHostRedirect)
        self.gh = None
        if auth != "none":
            self.gh = shutil.which("gh")
            if self.gh and self._gh("/rate_limit", False)[0] != 200:
                self.gh = None
            if auth == "gh" and not self.gh:
                raise CollectError("GitHub CLI is missing or not signed in. Run `gh auth login`, then retry.", 3, "no_access")
        self.used = 0
        self.budget = max_requests or (200 if self.gh else 50)

    def _gh(self, path: str, raw: bool):
        accept = "application/vnd.github.raw+json" if raw else "application/vnd.github+json"
        command = [self.gh, "api", "--hostname", "github.com", "--method", "GET", "-i", "-H", "Accept: " + accept, path.lstrip("/")]
        try:
            done = subprocess.run(command, capture_output=True, timeout=60, check=False)
        except subprocess.TimeoutExpired:
            return 0, {}, "timed out"
        except OSError as exc:
            return 0, {}, str(exc)
        out = done.stdout.decode("utf-8", "replace").replace("\r\n", "\n")
        head, _, body = out.partition("\n\n")
        match = re.match(r"HTTP/\S+ (\d{3})", head)
        if not match:
            return 0, {}, done.stderr.decode("utf-8", "replace")[:300]
        headers = {k.strip().lower(): v.strip() for k, _, v in (line.partition(":") for line in head.split("\n")[1:])}
        return int(match.group(1)), headers, body

    def _http(self, path: str, raw: bool):
        accept = "application/vnd.github.raw+json" if raw else "application/vnd.github+json"
        request = Request(API + path, headers={"Accept": accept, "User-Agent": AGENT})
        try:
            with self.opener.open(request, timeout=30) as reply:
                return reply.status, {k.lower(): v for k, v in reply.headers.items()}, reply.read().decode("utf-8", "replace")
        except HTTPError as exc:
            return exc.code, {k.lower(): v for k, v in exc.headers.items()}, exc.read().decode("utf-8", "replace")
        except (URLError, OSError) as exc:
            return 0, {}, str(getattr(exc, "reason", exc))

    def get(self, path: str, params: dict | None = None, raw: bool = False):
        """Return (data, headers) or raise CollectError with a plain explanation."""
        full = path + ("?" + urlencode(params) if params else "")
        for attempt in range(3):
            if self.used >= self.budget:
                raise CollectError(f"Stopped at the request budget of {self.budget}.", 4, "budget")
            self.used += 1
            status, headers, body = (self._gh if self.gh else self._http)(full, raw)
            if 200 <= status < 300:
                if raw:
                    return body, headers
                try:
                    return json.loads(body or "null"), headers
                except json.JSONDecodeError:
                    status, body = 0, "GitHub returned malformed JSON"
            if status in (403, 429):
                wait = headers.get("retry-after", "")
                limited = headers.get("x-ratelimit-remaining") == "0" or status == 429 or "rate limit" in body.lower()
                if wait.isdigit() and int(wait) <= 60 and attempt < 2:
                    time.sleep(int(wait))
                    continue
                if limited:
                    reset = headers.get("x-ratelimit-reset", "")
                    when = " It resets at " + datetime.fromtimestamp(int(reset), timezone.utc).strftime("%Y-%m-%d %H:%M UTC") + "." if reset.isdigit() else ""
                    hint = "" if self.gh else " Signing in with `gh auth login` raises the limit."
                    raise CollectError("GitHub rate limit reached." + when + hint, 4, "rate_limited")
                raise CollectError("GitHub refused access (HTTP 403).", 3, "no_access")
            if status == 401:
                raise CollectError("GitHub rejected the sign-in. Run `gh auth login` again.", 3, "no_access")
            if status in (404, 451):
                raise CollectError("Not found, or not visible to this GitHub sign-in.", 3, "not_found")
            if status in (409, 410):
                raise CollectError("Nothing available here (empty or disabled).", 3, "empty")
            if status and status < 500:
                raise CollectError(f"GitHub returned HTTP {status}.", 5, "failed")
            if attempt < 2:
                time.sleep(1 + 2 * attempt)
        raise CollectError(f"GitHub could not be reached (HTTP {status or 'none'}: {body[:160]}).", 5, "failed")

    def pages(self, path: str, params: dict, limit: int):
        """Return (items, truncated)."""
        items = []
        for page in range(1, limit + 1):
            try:
                data, headers = self.get(path, {**params, "per_page": 100, "page": page})
            except CollectError:
                if items:
                    return items, True
                raise
            items.extend(data)
            if 'rel="next"' not in headers.get("link", ""):
                return items, False
        return items, True


class Redactor:
    def __init__(self) -> None:
        self.found: list[dict] = []

    def clean(self, text, where: str, limit: int | None = None):
        """Redact first and cut afterwards, so a cut can never expose half a secret."""
        if not text:
            return ""
        for label, pattern in SECRET_PATTERNS:
            text, count = pattern.subn("[REDACTED]", text)
            if count:
                self.found.append({"where": where, "type": label, "count": count})
        return shorten(text, limit) if limit else text


def is_bot(user) -> bool:
    user = user or {}
    return user.get("type") == "Bot" or str(user.get("login", "")).endswith("[bot]")


def template_text(bodies) -> set:
    """Comments and long lines that recur across issues, which come from the issue form and not from a reporter."""
    seen = Counter()
    for body in bodies:
        seen.update({c.strip() for c in COMMENT.findall(body)} | {
            line.strip() for line in COMMENT.sub("", body).splitlines()
            if len(line.strip()) >= 25 and not re.search(r"\d|^\s*(?:#|```|~~~|Traceback|<!--)|-->", line)})
    return {text for text, count in seen.items() if count >= max(5, len(bodies) / 10)}


def without_template(body: str, template: set) -> str:
    """Drop form text from a body that is too long to keep whole, so the cut removes less of the report."""
    if len(body) <= BODY_CHARS:
        return body
    body = COMMENT.sub(lambda m: "" if m.group().strip() in template else m.group(), body)
    kept = (line for line in body.splitlines() if line.strip() not in template and not re.match(r"\s*[-*] \[ \] ", line))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept))


def shorten(text: str, limit: int) -> str:
    return text[:limit] + "\n[truncated]" if len(text) > limit else text


def slim_issue(item: dict, red: Redactor, template: set = frozenset()) -> dict:
    number, where = item["number"], f"issue:{item['number']}"
    body = shorten(without_template(red.clean(item.get("body"), where), template), BODY_CHARS)
    return {
        "number": number, "url": item["html_url"], "state": item["state"],
        "title": red.clean(item.get("title"), where), "body": body,
        "labels": [str(label.get("name", "")) for label in item.get("labels", []) if isinstance(label, dict)],
        "author": (item.get("user") or {}).get("login"), "bot": is_bot(item.get("user")),
        "association": item.get("author_association"), "comments": item.get("comments", 0),
        "reactions": (item.get("reactions") or {}).get("total_count", 0),
        "assigned": bool(item.get("assignees")), "milestone": (item.get("milestone") or {}).get("title"),
        "created_at": item["created_at"], "updated_at": item["updated_at"], "closed_at": item.get("closed_at"),
    }


def slim_pull(item: dict, red: Redactor) -> dict:
    where = f"pr:{item['number']}"
    return {
        "number": item["number"], "url": item["html_url"], "state": item["state"], "draft": bool(item.get("draft")),
        "title": red.clean(item.get("title"), where), "body": red.clean(item.get("body"), where, BODY_CHARS),
        "labels": [label["name"] for label in item.get("labels", [])],
        "author": (item.get("user") or {}).get("login"), "bot": is_bot(item.get("user")),
        "base": item["base"]["ref"], "head_sha": item["head"]["sha"],
        "created_at": item["created_at"], "updated_at": item["updated_at"], "merged_at": item.get("merged_at"),
        "detail": None,
    }


def code_lines(patch) -> int | None:
    """Changed lines that look like code rather than comments, docstrings or blanks. None when GitHub sent no patch."""
    if patch is None:
        return None
    changed = [line[1:].strip() for line in patch.split("\n") if line[:1] in "+-" and line[:3] not in ("+++", "---")]
    prose = re.compile(r"#|//|/\*|\*|<!--|\"{3}|'{3}|>>>|\.\.|:(?:param|type|returns?|rtype|raises?)\b|[A-Za-z`][^=(){};\[\]]*$")
    keyword = re.compile(r"(?:else|try|finally|return|break|continue|pass|raise|import|from|yield|end|do|if|for|while|del|assert|global)\b")
    return sum(1 for line in changed if line and (keyword.match(line) or not prose.match(line)))


def pull_detail(api: GitHub, base: str, pull: dict, red: Redactor, with_patch: bool) -> dict:
    where, number = f"pr:{pull['number']}", pull["number"]
    full, _ = api.get(f"{base}/pulls/{number}")
    files, cut = api.pages(f"{base}/pulls/{number}/files", {}, 3)
    detail = {
        "additions": full.get("additions"), "deletions": full.get("deletions"), "changed_files": full.get("changed_files"),
        "mergeable_state": full.get("mergeable_state"), "files_truncated": cut,
        "files": [{"path": f["filename"], "status": f["status"], "additions": f["additions"], "deletions": f["deletions"], "code_lines": code_lines(f.get("patch")),
                   **({"patch": red.clean(f.get("patch"), where, 3000)} if with_patch else {})} for f in files],
        "reviews": None, "checks": None,
    }
    try:
        reviews, _ = api.pages(f"{base}/pulls/{number}/reviews", {}, 1)
        detail["reviews"] = [{"user": (r.get("user") or {}).get("login"), "state": r.get("state")} for r in reviews]
        checks, _ = api.get(f"{base}/commits/{pull['head_sha']}/check-runs", {"per_page": 100})
        detail["checks"] = [{"name": c["name"], "status": c["status"], "conclusion": c.get("conclusion")} for c in checks.get("check_runs", [])]
    except CollectError as exc:
        detail["note"] = str(exc)
    return detail


def collect(api: GitHub, repository: str, focus_prs: list[int], focus_issues: list[int]) -> dict:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    red, coverage = Redactor(), {}
    signed_in = bool(api.gh)

    def section(name, fetch, default):
        """Run one step. A failure is recorded as missing evidence, never as zero."""
        try:
            value, status, note = fetch()
        except CollectError as exc:
            value, status, note = default, {"empty": "empty", "budget": "skipped"}.get(exc.kind, "failed"), str(exc)
        coverage[name] = {"status": status, "note": note}
        return value

    try:
        meta, _ = api.get(f"/repos/{repository}")
    except CollectError as exc:
        if exc.kind == "not_found":
            raise CollectError(f"{repository} was not found, or it is private and this GitHub sign-in cannot see it.", 3, "not_found")
        raise
    name = meta["full_name"]
    base = "/repos/" + name
    branch = meta.get("default_branch") or "main"
    evidence = {
        "schema": SCHEMA, "collected_at": now.isoformat(),
        "access": {"via": "github-cli" if signed_in else "anonymous", "read_only": True},
        "repository": {
            "full_name": name, "url": meta["html_url"], "description": red.clean(meta.get("description"), "repo", 500),
            "private": meta["private"], "archived": meta["archived"], "fork": meta["fork"], "default_branch": branch,
            "language": meta.get("language"), "topics": meta.get("topics", []), "stars": meta.get("stargazers_count"),
            "forks": meta.get("forks_count"), "size_kb": meta.get("size"), "has_issues": meta.get("has_issues"),
            "pr_policy": meta.get("pull_request_creation_policy"), "license": (meta.get("license") or {}).get("spdx_id"), "created_at": meta["created_at"], "pushed_at": meta.get("pushed_at"),
        },
        "coverage": coverage,
    }

    template: set = set()

    def pulls():
        items, cut = api.pages(base + "/pulls", {"state": "open", "sort": "updated", "direction": "desc"}, 3 if signed_in else 1)
        return [slim_pull(p, red) for p in items], "partial" if cut else "complete", f"{len(items)} open PRs collected" + (", more exist" if cut else "")

    def issues():
        if not meta.get("has_issues"):
            return [], "empty", "Issues are disabled for this repository"
        items, cut = api.pages(base + "/issues", {"state": "open", "sort": "updated", "direction": "desc"}, 5 if signed_in else 2)
        items = [i for i in items if "pull_request" not in i]
        template.update(template_text([i.get("body") or "" for i in items]))
        kept = [slim_issue(i, red, template) for i in items]
        return kept, "partial" if cut else "complete", f"{len(kept)} open issues collected" + (", most recently updated first; more exist" if cut else "")

    def recent():
        since = (now - timedelta(days=RECENT_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
        items, cut = api.pages(base + "/issues", {"state": "all", "since": since, "sort": "updated", "direction": "desc"}, 5 if signed_in else 2)
        def count(field, pr):
            return sum(1 for i in items if ("pull_request" in i) == pr and datetime.fromisoformat((i.get(field) or "1970-01-01T00:00:00Z").replace("Z", "+00:00")) >= now - timedelta(days=RECENT_DAYS))
        known = {i["number"] for i in evidence["issues"]}
        evidence["issues"] += [slim_issue(i, red, template) for i in items if "pull_request" not in i and i["number"] not in known]
        merged = sum(1 for i in items if (i.get("pull_request") or {}).get("merged_at") and i.get("closed_at")
                     and datetime.fromisoformat(i["closed_at"].replace("Z", "+00:00")) >= now - timedelta(days=RECENT_DAYS))
        return {"days": RECENT_DAYS, "issues_opened": count("created_at", False), "issues_closed": count("closed_at", False),
                "prs_opened": count("created_at", True), "prs_merged": merged}, "partial" if cut else "complete", "counts are lower bounds" if cut else ""

    def releases():
        items, _ = api.get(base + "/releases", {"per_page": 30})
        kept = [{"tag": r["tag_name"], "name": red.clean(r.get("name"), "release:" + r["tag_name"], 200), "url": r["html_url"], "prerelease": r["prerelease"],
                 "published_at": r.get("published_at"), "notes": red.clean(r.get("body"), "release:" + r["tag_name"], 3000)} for r in items if not r.get("draft")]
        return kept, "complete" if kept else "empty", f"{len(kept)} most recent releases" if kept else "No GitHub releases are published"

    def commits():
        since = (now - timedelta(days=COMMIT_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
        items, cut = api.pages(base + "/commits", {"sha": branch, "since": since}, 3 if signed_in else 1)
        rows = [{"sha": c["sha"], "date": c["commit"]["committer"]["date"], "author": (c.get("author") or {}).get("login") or "unlinked",
                 "bot": is_bot(c.get("author")), "subject": red.clean(c["commit"]["message"].split("\n")[0], "commit:" + c["sha"][:7], 160)} for c in items]
        return {"days": COMMIT_DAYS, "items": rows}, "partial" if cut else "complete", f"{len(rows)} commits in {COMMIT_DAYS} days" + (" or more" if cut else "")

    def tree():
        head, _ = api.get(f"{base}/branches/{quote(branch, safe='')}")
        data, _ = api.get(f"{base}/git/trees/{head['commit']['sha']}", {"recursive": 1})
        paths = [t["path"] for t in data["tree"] if t["type"] == "blob"]
        cut = data.get("truncated") or len(paths) > MAX_PATHS
        evidence["branch_head"] = {"date": head["commit"]["commit"]["committer"]["date"], "bot": is_bot(head["commit"].get("author"))}
        return {"commit": head["commit"]["sha"], "paths": paths[:MAX_PATHS]}, "partial" if cut else "complete", f"{len(paths)} files" + (", listing truncated" if cut else "")

    def unreleased():
        stable = next((r for r in evidence["releases"] if not r["prerelease"]), None)
        if not stable:
            return None, "empty", "No stable release to compare with"
        data, _ = api.get(f"{base}/compare/{quote(stable['tag'], safe='')}...{quote(branch, safe='')}")
        return {"base": stable["tag"], "url": data["html_url"], "ahead_by": data["ahead_by"], "behind_by": data["behind_by"],
                "files": [f["filename"] for f in data.get("files", [])]}, "complete", "GitHub lists at most 300 changed files here"

    def key_files():
        paths, found = set(evidence["tree"]["paths"]), {}
        root = [p for p in KEY_FILES if p in paths]
        nested = sorted((p for p in paths if MANIFESTS.match(p) and p not in root), key=lambda p: (p.startswith(".github/"), p.count("/"), p))
        chosen = (root + nested)[:14 if signed_in else 6]
        for path in chosen:
            text, _ = api.get(f"{base}/contents/{quote(path)}", raw=True)
            found[path] = red.clean(text, "file:" + path, FILE_CHARS)
        left = len(root + nested) - len(chosen)
        return found, ("partial" if left else "complete") if found else "empty", f"README, manifests and CI files within two folders of the root; {len(found)} read" + (f", {left} not read" if left else "")

    evidence["pulls"] = section("pull_requests", pulls, [])
    evidence["issues"] = section("issues", issues, [])
    evidence["recent"] = section("recent_activity", recent, None)
    evidence["releases"] = section("releases", releases, [])
    evidence["commits"] = section("commits", commits, None)
    evidence["tree"] = section("source_tree", tree, {"commit": None, "paths": []})
    evidence["unreleased"] = section("unreleased_changes", unreleased, None)
    evidence["files"] = section("key_files", key_files, {})

    # The repository counter mixes issues and PRs, so issues = counter - open PRs. Exact only when the PR list is complete.
    exact = coverage["pull_requests"]["status"] == "complete"
    evidence["totals"] = {"open_issues": max(0, meta["open_issues_count"] - len(evidence["pulls"])) if exact and meta.get("has_issues") else None,
                          "open_prs": len(evidence["pulls"]) if exact else None}

    if coverage["issues"]["status"] == "partial":
        # The list was cut short, so ask GitHub's search for exact counts instead of guessing from a sample.
        def counted():
            day = lambda n: (now - timedelta(days=n)).strftime("%Y-%m-%dT%H:%M:%SZ")
            questions = {"open": "is:open", "stale": f"is:open updated:<{day(STALE_DAYS)}", "unanswered": f"is:open comments:0 created:<{day(UNANSWERED_DAYS)}",
                         "opened_recently": f"created:>={day(RECENT_DAYS)}", "closed_recently": f"closed:>={day(RECENT_DAYS)}"}
            answers = {}
            for key, question in questions.items():
                data, _ = api.get("/search/issues", {"q": f"repo:{name} is:issue {question}", "per_page": 1})
                if data.get("incomplete_results"):
                    raise CollectError("GitHub search returned incomplete results.", 5, "failed")
                answers[key] = data["total_count"]
            return answers, "complete", "exact totals from GitHub search"
        evidence["counts"] = section("issue_counts", counted, None)
        if evidence["counts"]:
            evidence["totals"]["open_issues"] = evidence["counts"]["open"]

    known_pulls = {p["number"]: p for p in evidence["pulls"]}
    missed = []
    for number in focus_prs:
        try:
            if number not in known_pulls:
                item, _ = api.get(f"{base}/pulls/{number}")
                known_pulls[number] = slim_pull(item, red)
                evidence["pulls"].append(known_pulls[number])
        except CollectError as exc:
            missed.append(f"PR #{number}: {exc}")
    ranked = sorted(evidence["pulls"], key=lambda p: (p["number"] not in focus_prs, p["draft"], p["bot"]))
    done, stopped = 0, ""
    for pull in ranked[: max(20 if signed_in else 5, len(focus_prs))]:
        try:
            pull["detail"] = pull_detail(api, base, pull, red, pull["number"] in focus_prs)
            done += 1
        except CollectError as exc:
            stopped = str(exc)
            if exc.kind in ("budget", "rate_limited"):
                break
    total = len(evidence["pulls"])
    coverage["pull_request_details"] = {"status": "complete" if done == total else "partial" if done else "failed",
                                        "note": f"changed files read for {done} of {total} collected PRs. {stopped}".strip()}

    known_issues = {i["number"]: i for i in evidence["issues"]}
    for number in focus_issues:
        try:
            if number not in known_issues:
                item, _ = api.get(f"{base}/issues/{number}")
                if "pull_request" in item:
                    raise CollectError(f"this is a pull request, use --pr {number}", 2, "invalid_input")
                known_issues[number] = slim_issue(item, red, template)
                evidence["issues"].append(known_issues[number])
            thread, _ = api.pages(f"{base}/issues/{number}/comments", {}, 2)
            known_issues[number]["thread"] = [
                {"author": (c.get("user") or {}).get("login"), "association": c.get("author_association"), "created_at": c["created_at"],
                 "url": c["html_url"], "body": red.clean(c.get("body"), f"issue:{number}", 1500)} for c in thread]
        except CollectError as exc:
            missed.append(f"issue #{number}: {exc}")
    if focus_prs or focus_issues:
        coverage["requested_items"] = {"status": "failed" if missed else "complete", "note": "; ".join(missed)}
    evidence["focus"] = {"prs": focus_prs, "issues": focus_issues}
    evidence["redactions"] = red.found
    evidence["access"]["requests_used"] = api.used
    return evidence


def main(argv=None) -> int:
    getattr(sys.stdout, "reconfigure", lambda **_: None)(errors="replace")  # Windows consoles may lack a character
    parser = argparse.ArgumentParser(description="Collect read-only GitHub evidence for one repository.")
    parser.add_argument("repository", help="owner/name or https://github.com/owner/name")
    parser.add_argument("--out", default="repoguardian-report", help="output folder (default: ./repoguardian-report)")
    parser.add_argument("--auth", choices=("auto", "gh", "none"), default="auto", help="auto uses the GitHub CLI sign-in when there is one")
    parser.add_argument("--pr", type=int, action="append", default=[], metavar="N", help="also read this PR in depth (repeatable)")
    parser.add_argument("--issue", type=int, action="append", default=[], metavar="N", help="also read this issue's comments (repeatable)")
    parser.add_argument("--max-requests", type=int, help="request budget (default: 50 anonymous, 200 signed in)")
    args = parser.parse_args(argv)
    try:
        repository = parse_repository(args.repository)
        evidence = collect(GitHub(args.auth, args.max_requests), repository, args.pr, args.issue)
    except CollectError as exc:
        print(f"ERROR ({exc.kind}): {exc}", file=sys.stderr)
        return exc.code
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / ".gitignore").write_text("*\n", encoding="utf-8")
    target = out / "evidence.json"
    target.write_text(json.dumps(evidence, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"{evidence['repository']['full_name']}: wrote {target} ({evidence['access']['via']}, {evidence['access']['requests_used']} requests)")
    for name, item in evidence["coverage"].items():
        print(f"  {name}: {item['status']}" + (f" ({item['note']})" if item["note"] else ""))
    if evidence["redactions"]:
        print(f"  redacted {sum(r['count'] for r in evidence['redactions'])} credential-like value(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
