from __future__ import annotations

import hashlib
import threading
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from time import perf_counter
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Comment, Commit, Issue, PullRequest, Release, Repository
from app.github.client import GitHubEmptyRepositoryError, GitHubFeatureDisabledError, GitHubNotFoundError, GitHubRestService, GitHubServiceError, PrivateRepositoryNotAllowedError, github_service, validate_full_name
from app.services.indexing import index_repository

# Overlap between incremental syncs, so items updated during a sync are not missed.
CURSOR_OVERLAP = timedelta(minutes=5)
_locks: dict[int, threading.Lock] = {}
_locks_guard = threading.Lock()


class SyncInProgressError(RuntimeError):
    """Another sync of the same repository is running in this process."""


@contextmanager
def repository_sync_lock(repository_id: int):
    with _locks_guard:
        lock = _locks.setdefault(repository_id, threading.Lock())
    if not lock.acquire(blocking=False):
        raise SyncInProgressError("This repository is already being synchronized. Wait for it to finish.")
    try:
        yield
    finally:
        lock.release()


def stable_github_int(value: object) -> int:
    text = str(value or "0")
    if text.isdigit():
        return int(text)
    return int(hashlib.sha256(text.encode("utf-8")).hexdigest()[:12], 16) % 2_000_000_000


def parse_dt(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None


def label_names(labels: list[dict[str, Any]] | None) -> list[str]:
    return [label.get("name", "") for label in labels or [] if label.get("name")]


def connect_repository(db: Session, full_name: str, github: GitHubRestService | None = None) -> tuple[Repository, bool]:
    full_name = validate_full_name(full_name)
    github = github or github_service()
    metadata = github.get_repository(full_name)
    if settings.public_analysis_mode and metadata.get("isPrivate"):
        # The server's own credential may see private repositories that visitors must not.
        raise PrivateRepositoryNotAllowedError("This public deployment only analyzes public repositories")
    canonical = metadata.get("nameWithOwner") or full_name
    owner, _, name = canonical.partition("/")
    github_id = stable_github_int(metadata.get("id"))
    # Match on the id first, so a renamed repository keeps its history.
    repo = db.query(Repository).filter_by(github_id=github_id).one_or_none() or db.query(Repository).filter_by(full_name=canonical).one_or_none()
    created = repo is None
    if repo is None:
        repo = Repository(github_id=github_id, created_at=parse_dt(metadata.get("createdAt")) or datetime.now(UTC))
        db.add(repo)
    repo.github_id = github_id
    repo.owner = owner
    repo.name = name
    repo.full_name = canonical
    repo.description = metadata.get("description")
    repo.html_url = metadata["url"]
    repo.default_branch = (metadata.get("defaultBranchRef") or {}).get("name") or "main"
    repo.language = (metadata.get("primaryLanguage") or {}).get("name")
    repo.stars = metadata.get("stargazerCount") or 0
    repo.updated_at = parse_dt(metadata.get("updatedAt")) or datetime.now(UTC)
    repo.is_private = metadata.get("isPrivate")
    repo.is_archived = metadata.get("isArchived")
    repo.pushed_at = parse_dt(metadata.get("pushedAt"))
    repo.sync_state = dict(repo.sync_state or {}) | {"license": metadata.get("license"), "topics": metadata.get("topics") or [], "size_kb": metadata.get("sizeKb")}
    db.commit()
    db.refresh(repo)
    return repo, created


def _apply_issue(issue: Issue, item: dict[str, Any], now: datetime) -> None:
    issue.github_id = stable_github_int(item.get("id"))
    issue.title = (item.get("title") or "(untitled)")[:1024]
    issue.body = item.get("body") or ""
    issue.state = item.get("state") or "UNKNOWN"
    issue.author = (item.get("author") or {}).get("login")
    issue.labels = label_names(item.get("labels"))
    issue.html_url = item["url"]
    issue.created_at = parse_dt(item.get("createdAt"))
    issue.updated_at = parse_dt(item.get("updatedAt"))
    issue.closed_at = parse_dt(item.get("closedAt"))
    issue.last_synced_at = now


def _apply_pull_request(pr: PullRequest, item: dict[str, Any], now: datetime) -> None:
    pr.github_id = stable_github_int(item.get("id"))
    pr.title = (item.get("title") or "(untitled)")[:1024]
    pr.body = item.get("body") or ""
    pr.state = item.get("state") or "UNKNOWN"
    pr.author = (item.get("author") or {}).get("login")
    pr.html_url = item["url"]
    pr.created_at = parse_dt(item.get("createdAt"))
    pr.updated_at = parse_dt(item.get("updatedAt"))
    pr.merged_at = parse_dt(item.get("mergedAt"))
    pr.is_draft = item.get("isDraft")
    pr.base_ref = item.get("baseRef")
    pr.labels = label_names(item.get("labels"))
    pr.last_synced_at = now


class RepositorySync:
    """One synchronization run, split into steps so progress can be reported as it happens."""

    def __init__(self, db: Session, repository_id: int, github: GitHubRestService | None = None) -> None:
        repo = db.get(Repository, repository_id)
        if not repo:
            raise ValueError("Repository not found")
        self.db = db
        self.repo = repo
        self.github = github or github_service()
        self.limits = settings.sync_limits
        self.state: dict[str, Any] = dict(repo.sync_state or {})
        self.cursors: dict[str, str] = dict(self.state.get("cursors") or {})
        self.coverage: dict[str, Any] = dict(self.state.get("coverage") or {})
        self.started = datetime.now(UTC)

    def _since(self, kind: str) -> str | None:
        return self.cursors.get(kind)

    def _finish(self, kind: str, fetched: int, limit: int, incremental: bool) -> None:
        """Record what was read and whether a limit cut it short, so coverage gaps stay visible."""
        capped = fetched >= limit
        previous = dict(self.coverage.get(kind) or {})
        self.coverage[kind] = {"limit": limit, "limit_reached": capped or (incremental and bool(previous.get("limit_reached"))), "last_fetched": fetched, "incremental": incremental}
        self.cursors[kind] = (self.started - CURSOR_OVERLAP).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.state |= {"cursors": self.cursors, "coverage": self.coverage}
        self.repo.sync_state = dict(self.state)
        self.db.commit()

    def issues(self) -> dict[str, int]:
        since, limit = self._since("issues"), self.limits["issues"]
        try:
            items = self.github.get_repository_issues(self.repo.full_name, limit=limit, **({"since": since} if since else {}))
            self.state["issues_disabled"] = False
        except GitHubFeatureDisabledError:
            self.state["issues_disabled"] = True
            items = []
        existing = {row.github_issue_number: row for row in self.db.query(Issue).filter_by(repository_id=self.repo.id)}
        counts = {"issues_added": 0, "issues_updated": 0}
        for item in items:
            issue = existing.get(item["number"])
            counts["issues_updated" if issue else "issues_added"] += 1
            if issue is None:
                issue = Issue(repository_id=self.repo.id, github_issue_number=item["number"], analysis_status="PENDING")
                existing[item["number"]] = issue
                self.db.add(issue)
            _apply_issue(issue, item, self.started)
        self.db.flush()
        self._finish("issues", len(items), limit, bool(since))
        return counts | self._comments(existing)

    def _comments(self, issues: dict[int, Issue]) -> dict[str, int]:
        counts = {"comments_added": 0, "comments_updated": 0}
        limit = self.limits["comments"]
        if not limit or not issues:
            return counts
        since = self._since("comments")
        lister = getattr(self.github, "get_repository_comments", None)
        if lister:
            items = lister(self.repo.full_name, limit=limit, since=since)
        else:
            items = [dict(comment, issue_number=number) for number in issues for comment in self.github.get_issue_comments(self.repo.full_name, number)][:limit]
        existing = {row.github_id: row for row in self.db.query(Comment).filter_by(repository_id=self.repo.id)}
        for item in items:
            issue = issues.get(item.get("issue_number"))
            if not issue:
                continue  # a comment on a pull request, or on an issue outside the sync window
            comment = existing.get(item["id"])
            counts["comments_updated" if comment else "comments_added"] += 1
            if comment is None:
                comment = Comment(repository_id=self.repo.id, github_id=item["id"])
                existing[item["id"]] = comment
                self.db.add(comment)
            comment.issue_id = issue.id
            comment.author = item.get("user")
            comment.body = item.get("body") or ""
            comment.html_url = item.get("html_url")
            comment.created_at = parse_dt(item.get("created_at"))
            comment.updated_at = parse_dt(item.get("updated_at"))
        self._finish("comments", len(items), limit, bool(since))
        return counts

    def pull_requests(self) -> dict[str, int]:
        since, limit = self._since("pull_requests"), self.limits["pull_requests"]
        items = self.github.get_pull_requests(self.repo.full_name, limit=limit, **({"since": since} if since else {}))
        existing = {row.github_pr_number: row for row in self.db.query(PullRequest).filter_by(repository_id=self.repo.id)}
        counts = {"pull_requests_added": 0, "pull_requests_updated": 0}
        for item in items:
            pr = existing.get(item["number"])
            counts["pull_requests_updated" if pr else "pull_requests_added"] += 1
            if pr is None:
                pr = PullRequest(repository_id=self.repo.id, github_pr_number=item["number"])
                existing[item["number"]] = pr
                self.db.add(pr)
            _apply_pull_request(pr, item, self.started)
        self.db.flush()
        counts["pull_request_files_read"] = self._pull_request_files(list(existing.values()))
        self._finish("pull_requests", len(items), limit, bool(since))
        return counts

    def _pull_request_files(self, rows: list[PullRequest]) -> int:
        """Read changed files for open PRs first, then the most recently merged ones."""
        reader = getattr(self.github, "get_pull_request_files", None)
        if not reader:
            return 0
        stale = [pr for pr in rows if pr.files is None or (pr.state == "OPEN" and _newer(pr.updated_at, pr.files_synced_at))]
        stale.sort(key=lambda pr: (pr.state == "OPEN", pr.merged_at is not None, _sortable(pr.updated_at)), reverse=True)
        read = 0
        for pr in stale[: self.limits["pr_files"]]:
            try:
                pr.files = reader(self.repo.full_name, pr.github_pr_number)
            except GitHubNotFoundError:
                continue
            pr.files_synced_at = self.started
            read += 1
        return read

    def releases(self) -> dict[str, int]:
        limit = self.limits["releases"]
        items = self.github.get_releases(self.repo.full_name, limit=limit)
        existing = {row.tag: row for row in self.db.query(Release).filter_by(repository_id=self.repo.id)}
        counts = {"releases_added": 0, "releases_updated": 0}
        for item in items:
            tag = item["tagName"]
            release = existing.get(tag)
            counts["releases_updated" if release else "releases_added"] += 1
            if release is None:
                release = Release(repository_id=self.repo.id, tag=tag)
                existing[tag] = release
                self.db.add(release)
            release.github_id = stable_github_int(item.get("id"))
            release.name = item.get("name")
            release.body = item.get("body") or ""
            release.html_url = item["url"]
            release.published_at = parse_dt(item.get("publishedAt"))
            release.last_synced_at = self.started
        self._finish("releases", len(items), limit, False)
        return counts

    def commits(self) -> dict[str, int]:
        reader = getattr(self.github, "get_commits", None)
        if not reader:
            return {"commits_added": 0}
        since, limit = self._since("commits"), self.limits["commits"]
        try:
            items = reader(self.repo.full_name, self.repo.default_branch, limit=limit, since=since)
        except GitHubEmptyRepositoryError:
            self.state["empty"] = True
            items = []
        else:
            self.state["empty"] = False
        existing = {sha for (sha,) in self.db.query(Commit.sha).filter_by(repository_id=self.repo.id)}
        added = 0
        for item in items:
            if item["sha"] in existing:
                continue
            existing.add(item["sha"])
            self.db.add(Commit(repository_id=self.repo.id, sha=item["sha"], message=item["message"][:4000], author=item.get("author"), html_url=item["url"], committed_at=parse_dt(item.get("committedAt"))))
            added += 1
        self._finish("commits", len(items), limit, bool(since))
        return {"commits_added": added}

    def complete(self) -> int:
        self.repo.last_synced_at = datetime.now(UTC)
        self.db.commit()
        return index_repository(self.db, self.repo.id)

    @property
    def bounded(self) -> bool:
        return any(bool(row.get("limit_reached")) for row in self.coverage.values() if isinstance(row, dict))


def _sortable(value: datetime | None) -> float:
    return (value.replace(tzinfo=UTC) if value and value.tzinfo is None else value).timestamp() if value else 0.0


def _newer(left: datetime | None, right: datetime | None) -> bool:
    return bool(left) and (right is None or _sortable(left) > _sortable(right))


def sync_repository(db: Session, repository_id: int, github: GitHubRestService | None = None) -> dict[str, object]:
    start = perf_counter()
    with repository_sync_lock(repository_id):
        sync = RepositorySync(db, repository_id, github)
        try:
            counts = sync.issues() | sync.pull_requests() | sync.releases() | sync.commits()
            documents = sync.complete()
        except GitHubServiceError:
            db.rollback()
            raise
    return {**counts, "documents_indexed": documents, "duration": round(perf_counter() - start, 3), "bounded_initial_review": sync.bounded, "coverage": sync.coverage}
