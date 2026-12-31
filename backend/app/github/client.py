"""GitHub access.

Reads go through one REST implementation with pagination, bounded retries and typed
errors. `GitHubCliService` only differs in where its credential comes from (the
`gh` CLI login) and in being the single class allowed to perform the two
human-approved write actions.
"""

from __future__ import annotations

import base64
import json
import logging
import re
import shutil
import subprocess
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from app.core.config import settings
from app.github.ahead import each

logger = logging.getLogger(__name__)
API_HOST = "api.github.com"
FULL_NAME_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/[A-Za-z0-9_.-]{1,100}$")


class GitHubServiceError(RuntimeError):
    code = "GITHUB_ERROR"
    status_code = 502


class GitHubAuthenticationError(GitHubServiceError):
    code = "GITHUB_ACCESS_DENIED"
    status_code = 401


class GitHubNotFoundError(GitHubServiceError):
    code = "GITHUB_NOT_FOUND"
    status_code = 404


class GitHubFeatureDisabledError(GitHubServiceError):
    code = "GITHUB_FEATURE_DISABLED"
    status_code = 409


class GitHubRateLimitError(GitHubServiceError):
    code = "GITHUB_RATE_LIMITED"
    status_code = 429


class GitHubNetworkError(GitHubServiceError):
    code = "GITHUB_UNREACHABLE"
    status_code = 502


class GitHubEmptyRepositoryError(GitHubServiceError):
    code = "REPOSITORY_EMPTY"
    status_code = 409


class PrivateRepositoryNotAllowedError(GitHubServiceError):
    code = "PRIVATE_REPOSITORY_NOT_ALLOWED"
    status_code = 403


class _SameHostRedirect(HTTPRedirectHandler):
    """Follow redirects for renamed repositories, but never off api.github.com."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        target = urlparse(newurl)
        if target.scheme != "https" or target.hostname != API_HOST:
            raise GitHubServiceError("GitHub redirected to an unexpected host")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = build_opener(_SameHostRedirect)


class _ArchiveRedirect(HTTPRedirectHandler):
    """Archives are served from codeload.github.com; the credential is not forwarded there."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        target = urlparse(newurl)
        if target.scheme != "https" or target.hostname not in {API_HOST, "codeload.github.com"}:
            raise GitHubServiceError("GitHub redirected to an unexpected host")
        # urllib keeps the old Host header on the request. codeload.github.com answers 400 to it.
        drop = {"host"} if target.hostname == API_HOST else {"host", "authorization"}
        safe = {key: value for key, value in req.header_items() if key.lower() not in drop}
        return Request(newurl, headers=safe)


_archive_opener = build_opener(_ArchiveRedirect)


def urlopen(request: Request, timeout: int = 30):
    return _opener.open(request, timeout=timeout)


def validate_full_name(full_name: str) -> str:
    owner_repo = full_name.strip()
    if not FULL_NAME_RE.match(owner_repo) or owner_repo.split("/")[1] in {".", ".."}:
        raise ValueError("Repository must be in owner/name format")
    return owner_repo


def _header(headers: Any, name: str) -> str | None:
    getter = getattr(headers, "get", None)
    return getter(name) if getter else None


def _login(item: dict[str, Any]) -> dict[str, Any]:
    return {"login": (item.get("user") or {}).get("login")}


def _labels(item: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"name": label.get("name")} for label in item.get("labels") or [] if isinstance(label, dict)]


def _issue(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": item.get("id"),
        "number": item.get("number"),
        "title": item.get("title") or "",
        "body": item.get("body"),
        "state": str(item.get("state", "")).upper(),
        "author": _login(item),
        "labels": _labels(item),
        "url": item.get("html_url"),
        "createdAt": item.get("created_at"),
        "updatedAt": item.get("updated_at"),
        "closedAt": item.get("closed_at"),
    }


def _pull_request(item: dict[str, Any]) -> dict[str, Any]:
    state = str(item.get("state", "")).upper()
    return {
        "id": item.get("id"),
        "number": item.get("number"),
        "title": item.get("title") or "",
        "body": item.get("body"),
        "state": "MERGED" if item.get("merged_at") else state,
        "author": _login(item),
        "labels": _labels(item),
        "url": item.get("html_url"),
        "isDraft": bool(item.get("draft")),
        "baseRef": (item.get("base") or {}).get("ref"),
        "headRef": (item.get("head") or {}).get("ref"),
        "createdAt": item.get("created_at"),
        "updatedAt": item.get("updated_at"),
        "mergedAt": item.get("merged_at"),
    }


@dataclass(frozen=True)
class GitHubRestService:
    api_base: str = f"https://{API_HOST}"
    pages_at_once: int = 4  # after a full first page. Only when signed in: without that, GitHub allows 60 requests an hour

    def _token(self) -> str | None:
        return settings.github_token

    @property
    def signed_in(self) -> bool:
        return bool(self._token())

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/vnd.github+json", "User-Agent": "RepoGuardian-RHD", "X-GitHub-Api-Version": "2022-11-28"}
        token = self._token()
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    def _open(self, request: Request, timeout: int) -> Any:
        return urlopen(request, timeout=timeout)

    def _pause(self, seconds: float) -> None:
        time.sleep(seconds)

    def _request(self, path: str, timeout: int = 30) -> Any:
        """GET one page. Retries transient failures; explains permanent ones."""
        attempt = 0
        while True:
            request = Request(f"{self.api_base.rstrip('/')}{path}", headers=self._headers())
            try:
                with self._open(request, timeout) as response:
                    body = response.read()
                return json.loads(body.decode("utf-8")) if body else None
            except HTTPError as exc:
                wait = self._raise_or_wait(exc, attempt)
            except (URLError, TimeoutError, ConnectionError) as exc:
                if attempt >= settings.github_max_retries:
                    raise GitHubNetworkError("Could not reach GitHub. Check the internet connection and try again.") from exc
                wait = 0.5 * 2**attempt
            except json.JSONDecodeError as exc:
                raise GitHubServiceError("GitHub returned a malformed response") from exc
            attempt += 1
            self._pause(wait)

    def _raise_or_wait(self, exc: HTTPError, attempt: int) -> float:
        """Return seconds to wait before a retry, or raise a typed error."""
        code = exc.code
        remaining = _header(exc.headers, "x-ratelimit-remaining")
        retry_after = _header(exc.headers, "retry-after")
        if code == 429 or (code == 403 and (remaining == "0" or retry_after)):
            wait = float(retry_after) if retry_after and retry_after.isdigit() else None
            if wait is not None and wait <= settings.github_max_wait_seconds and attempt < settings.github_max_retries:
                return wait
            reset = _header(exc.headers, "x-ratelimit-reset")
            minutes = max(1, round((int(reset) - time.time()) / 60)) if reset and reset.isdigit() else 0
            when = f" Try again in about {minutes} minute{'s' if minutes != 1 else ''}." if minutes else " Try again later."
            hint = "" if self._token() else " Signing in with the GitHub CLI (gh auth login) raises the limit from 60 to 5,000 requests an hour."
            raise GitHubRateLimitError(f"GitHub's request limit is used up.{when}{hint}") from exc
        if code == 401:
            raise GitHubAuthenticationError("GitHub rejected the configured credentials. Sign in again with: gh auth login") from exc
        if code in {403, 451}:
            raise GitHubAuthenticationError("GitHub denied access to this resource. The signed-in account may not have permission.") from exc
        if code == 404:
            raise GitHubNotFoundError("This repository was not found. Check the spelling. If it is private, sign in with an account that can see it: gh auth login") from exc
        if code == 410:
            raise GitHubFeatureDisabledError("This feature is turned off in the repository's GitHub settings") from exc
        if code == 409:
            raise GitHubEmptyRepositoryError("The repository is empty: it has no commits yet") from exc
        if code >= 500 and attempt < settings.github_max_retries:
            return 0.5 * 2**attempt
        raise GitHubServiceError(f"GitHub API failed with HTTP {code}") from exc

    def _paginate(
        self,
        path: str,
        params: dict[str, Any],
        limit: int,
        keep: Callable[[dict[str, Any]], bool] | None = None,
        stop: Callable[[dict[str, Any]], bool] | None = None,
    ) -> list[dict[str, Any]]:
        """Collect up to `limit` kept rows. `stop` ends early on date-sorted lists."""
        rows: list[dict[str, Any]] = []
        max_pages = max(2, (limit // 100 + 1) * 4)

        def read(page: int) -> Any:
            return self._request(f"{path}?{urlencode({**params, 'per_page': 100, 'page': page})}") or []

        def pages() -> Iterator[Any]:
            """The first page alone. When it is full, the next ones a few at a time."""
            yield read(1)
            at, step = 2, self.pages_at_once if self.signed_in else 1
            while at <= max_pages:
                numbers = list(range(at, min(at + step, max_pages + 1)))
                if step == 1:
                    yield read(at)
                else:
                    yield from each(read, numbers)
                at += step

        for batch in pages():
            if not isinstance(batch, list):
                raise GitHubServiceError("GitHub returned an unexpected list response")
            for item in batch:
                if stop and stop(item):
                    return rows
                if keep is None or keep(item):
                    rows.append(item)
                    if len(rows) >= limit:
                        return rows
            if len(batch) < 100:
                break
        return rows

    @staticmethod
    def _repo_path(full_name: str) -> str:
        return f"/repos/{quote(validate_full_name(full_name), safe='/')}"

    def get_repository(self, full_name: str) -> dict[str, Any]:
        item = self._request(self._repo_path(full_name))
        return {
            "id": item.get("id"),
            "owner": {"login": (item.get("owner") or {}).get("login")},
            "name": item.get("name"),
            "nameWithOwner": item.get("full_name"),
            "description": item.get("description"),
            "url": item.get("html_url"),
            "defaultBranchRef": {"name": item.get("default_branch")},
            "primaryLanguage": {"name": item.get("language")} if item.get("language") else None,
            "stargazerCount": item.get("stargazers_count") or 0,
            "createdAt": item.get("created_at"),
            "updatedAt": item.get("updated_at"),
            "pushedAt": item.get("pushed_at"),
            "isPrivate": bool(item.get("private")),
            "isArchived": bool(item.get("archived")),
            "sizeKb": item.get("size") or 0,
            "license": (item.get("license") or {}).get("spdx_id"),
            "topics": item.get("topics") or [],
            "openIssuesAndPrs": item.get("open_issues_count"),
        }

    def get_repository_issues(self, full_name: str, state: str = "all", limit: int = 100, since: str | None = None) -> list[dict[str, Any]]:
        # This endpoint mixes pull requests in, so they are filtered while paging.
        params = {"state": state, "sort": "updated", "direction": "desc"} | ({"since": since} if since else {})
        rows = self._paginate(f"{self._repo_path(full_name)}/issues", params, limit, keep=lambda item: "pull_request" not in item)
        if not rows and not since and self._request(self._repo_path(full_name)).get("has_issues") is False:
            raise GitHubFeatureDisabledError("Issues are turned off in the repository's GitHub settings")
        return [_issue(item) for item in rows]

    def get_issue(self, full_name: str, number: int) -> dict[str, Any]:
        return _issue(self._request(f"{self._repo_path(full_name)}/issues/{int(number)}"))

    def get_issue_comments(self, full_name: str, number: int) -> list[dict[str, Any]]:
        return [self._comment(item) for item in self._paginate(f"{self._repo_path(full_name)}/issues/{int(number)}/comments", {}, 300)]

    def get_repository_comments(self, full_name: str, limit: int = 500, since: str | None = None) -> list[dict[str, Any]]:
        """All issue comments in one listing, instead of one request per issue."""
        params = {"sort": "updated", "direction": "desc"} | ({"since": since} if since else {})
        return [self._comment(item) for item in self._paginate(f"{self._repo_path(full_name)}/issues/comments", params, limit)]

    @staticmethod
    def _comment(item: dict[str, Any]) -> dict[str, Any]:
        number = str(item.get("issue_url") or "").rsplit("/", 1)[-1]
        return {
            "id": item.get("id"),
            "issue_number": int(number) if number.isdigit() else None,
            "user": (item.get("user") or {}).get("login"),
            "body": item.get("body"),
            "html_url": item.get("html_url"),
            "created_at": item.get("created_at"),
            "updated_at": item.get("updated_at"),
        }

    def get_pull_requests(self, full_name: str, state: str = "all", limit: int = 100, since: str | None = None) -> list[dict[str, Any]]:
        params = {"state": state, "sort": "updated", "direction": "desc"}
        stop = (lambda item: str(item.get("updated_at") or "") < since) if since else None
        path = self._repo_path(full_name)
        try:
            return [_pull_request(item) for item in self._paginate(f"{path}/pulls", params, limit, stop=stop)]
        except GitHubNotFoundError:
            # GitHub answers 404 here when the repository exists but its pull requests are turned off.
            if self._request(path).get("has_pull_requests") is False:
                raise GitHubFeatureDisabledError("Pull requests are turned off in the repository's GitHub settings") from None
            raise

    def get_pull_request(self, full_name: str, number: int) -> dict[str, Any]:
        return _pull_request(self._request(f"{self._repo_path(full_name)}/pulls/{int(number)}"))

    def get_pull_request_files(self, full_name: str, number: int, limit: int = 300) -> list[dict[str, Any]]:
        rows = self._paginate(f"{self._repo_path(full_name)}/pulls/{int(number)}/files", {}, limit)
        return [
            {"path": item.get("filename"), "status": item.get("status"), "additions": item.get("additions") or 0, "deletions": item.get("deletions") or 0}
            for item in rows
        ]

    def get_releases(self, full_name: str, limit: int = 30) -> list[dict[str, Any]]:
        rows = self._paginate(f"{self._repo_path(full_name)}/releases", {}, limit, keep=lambda item: not item.get("draft"))
        return [
            {"id": item.get("id"), "tagName": item.get("tag_name"), "name": item.get("name"), "body": item.get("body"), "url": item.get("html_url"), "publishedAt": item.get("published_at")}
            for item in rows
        ]

    def get_commits(self, full_name: str, branch: str, limit: int = 200, since: str | None = None) -> list[dict[str, Any]]:
        params = {"sha": branch} | ({"since": since} if since else {})
        rows = []
        for item in self._paginate(f"{self._repo_path(full_name)}/commits", params, limit):
            commit = item.get("commit") or {}
            author = commit.get("author") or {}
            rows.append(
                {
                    "sha": item.get("sha"),
                    "message": commit.get("message") or "",
                    "author": (item.get("author") or {}).get("login") or author.get("name"),
                    "url": item.get("html_url"),
                    "committedAt": author.get("date"),
                }
            )
        return rows

    def get_repository_tree(self, full_name: str, branch: str, limit: int = 500) -> list[dict[str, Any]]:
        return self.get_tree(full_name, branch)["entries"][:limit]

    def get_tree(self, full_name: str, branch: str) -> dict[str, Any]:
        item = self._request(f"{self._repo_path(full_name)}/git/trees/{quote(branch, safe='')}?recursive=1", timeout=60)
        return {"entries": list(item.get("tree") or []), "truncated": bool(item.get("truncated")), "sha": item.get("sha")}

    def get_file_text(self, full_name: str, path: str, ref: str) -> str | None:
        item = self._request(f"{self._repo_path(full_name)}/contents/{quote(path, safe='/')}?ref={quote(ref, safe='')}")
        if not isinstance(item, dict) or item.get("type") != "file" or item.get("encoding") != "base64":
            return None
        try:
            return base64.b64decode(str(item.get("content") or "")).decode("utf-8", errors="replace")
        except ValueError:
            return None

    def get_archive(self, full_name: str, ref: str, max_bytes: int) -> bytes | None:
        """The whole source tree in one request. None when it is unavailable or too large."""
        request = Request(f"{self.api_base.rstrip('/')}{self._repo_path(full_name)}/tarball/{quote(ref, safe='')}", headers=self._headers())
        try:
            with _archive_opener.open(request, timeout=60) as response:
                data = response.read(max_bytes + 1)
        except (HTTPError, URLError, TimeoutError, ConnectionError, GitHubServiceError) as exc:
            logger.warning("source archive unavailable, reading files one by one: %s %s", type(exc).__name__, getattr(exc, "code", ""))
            return None
        return data if len(data) <= max_bytes else None

    def get_label(self, full_name: str, label: str) -> dict[str, Any]:
        return self._request(f"{self._repo_path(full_name)}/labels/{quote(label, safe='')}")

    def add_issue_label(self, full_name: str, number: int, label: str) -> dict[str, Any]:
        raise GitHubServiceError("The read-only GitHub client does not execute write actions")

    def post_issue_comment(self, full_name: str, number: int, body: str) -> dict[str, Any]:
        raise GitHubServiceError("The read-only GitHub client does not execute write actions")


def _gh_path() -> str:
    if settings.github_cli_path:
        return settings.github_cli_path
    found = shutil.which("gh")
    if found:
        return found
    fallback = Path("C:/Program Files/GitHub CLI/gh.exe")
    if fallback.exists():
        return str(fallback)
    raise GitHubServiceError("GitHub CLI is not available")


@lru_cache(maxsize=1)
def _cli_token(_time_bucket: int) -> str | None:
    """Read the `gh` login, held in memory for at most five minutes and never logged."""
    try:
        result = subprocess.run([_gh_path(), "auth", "token"], capture_output=True, text=True, timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired, GitHubServiceError):
        return None
    return result.stdout.strip() or None if result.returncode == 0 else None


@dataclass(frozen=True)
class GitHubCliService(GitHubRestService):
    def _token(self) -> str | None:
        return _cli_token(int(time.time() // 300)) or settings.github_token

    def _gh_write(self, args: list[str]) -> Any:
        try:
            result = subprocess.run([_gh_path(), "api", *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30, check=False)
        except subprocess.TimeoutExpired as exc:
            raise GitHubNetworkError("GitHub request timed out") from exc
        if result.returncode != 0:
            message = (result.stderr or "GitHub CLI command failed").strip()[:300]
            lowered = message.lower()
            if "not logged into" in lowered or "authentication" in lowered:
                raise GitHubAuthenticationError("The GitHub CLI is not signed in. Run: gh auth login")
            if "http 404" in lowered or "not found" in lowered:
                raise GitHubNotFoundError(message)
            raise GitHubServiceError(message)
        try:
            return json.loads(result.stdout) if result.stdout.strip() else None
        except json.JSONDecodeError as exc:
            raise GitHubServiceError("GitHub returned a malformed response") from exc

    def add_issue_label(self, full_name: str, number: int, label: str) -> dict[str, Any]:
        return self._gh_write([f"repos/{validate_full_name(full_name)}/issues/{int(number)}/labels", "-X", "POST", "-f", f"labels[]={label}"])

    def post_issue_comment(self, full_name: str, number: int, body: str) -> dict[str, Any]:
        return self._gh_write([f"repos/{validate_full_name(full_name)}/issues/{int(number)}/comments", "-X", "POST", "-f", f"body={body}", "--jq", "{id,html_url,body}"])


def github_service() -> GitHubRestService:
    """Pick the reader for the configured auth mode. Public deployments never use a CLI login."""
    if settings.public_analysis_mode or settings.github_auth_mode in {"token", "app"}:
        return GitHubRestService()
    if settings.github_auth_mode == "auto" and settings.github_token:
        return GitHubRestService()
    try:
        _gh_path()
        return GitHubCliService()
    except GitHubServiceError:
        return GitHubRestService()


def github_access_status() -> dict[str, Any]:
    """How GitHub is reached right now, without exposing any credential."""
    service = github_service()
    signed_in = bool(service._token())
    source = "none"
    if signed_in:
        source = "github_cli" if isinstance(service, GitHubCliService) and _cli_token(int(time.time() // 300)) else "environment"
    result: dict[str, Any] = {"signed_in": signed_in, "credential_source": source, "reachable": False, "rate_limit": None, "detail": None}
    try:
        core = ((service._request("/rate_limit", timeout=8) or {}).get("resources") or {}).get("core") or {}
        result |= {"reachable": True, "rate_limit": {key: core.get(key) for key in ("limit", "remaining", "reset")}}
    except GitHubServiceError as exc:
        result["detail"] = str(exc)
    return result
