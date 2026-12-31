"""Reads what an analysis will ask for next, at the same time instead of one after the other.

The stages of an analysis stay as they are. When a stage asks for something that is already on its way,
it gets that answer. Everything else goes to GitHub as before, so a wrong guess costs time and nothing else.
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any

from app.core.config import settings

READERS = 10  # requests at the same time. GitHub allows 100


def _key(name: str, args: tuple[Any, ...], given: dict[str, Any]) -> tuple[Any, ...]:
    return (name, *args, *sorted(given.items()))


class ReadAhead:
    def __init__(self, github: Any) -> None:
        self._github = github
        self._pool = ThreadPoolExecutor(READERS, thread_name_prefix="github")
        self._answers: dict[tuple[Any, ...], Future[Any]] = {}
        self._archive: Future[tuple[str, bytes | None] | None] | None = None

    def expect(self, name: str, *args: Any, **given: Any) -> None:
        read = getattr(self._github, name, None)
        if read:
            self._answers[_key(name, args, given)] = self._pool.submit(read, *args, **given)

    def expect_source(self, full_name: str, branch: str, known: str | None, max_bytes: int) -> None:
        """The newest commit, and then its files, unless that commit was already read."""
        if not hasattr(self._github, "get_archive") or not hasattr(self._github, "get_commits"):
            return
        heads: Future[Any] = Future()

        def read() -> tuple[str, bytes | None] | None:
            try:
                found = self._github.get_commits(full_name, branch, limit=1)
            except BaseException as exc:
                heads.set_exception(exc)
                return None
            heads.set_result(found)
            if not found or found[0]["sha"] == known:
                return None
            return found[0]["sha"], self._github.get_archive(full_name, found[0]["sha"], max_bytes)

        self._answers[_key("get_commits", (full_name, branch), {"limit": 1})] = heads
        self._archive = self._pool.submit(read)

    def get_archive(self, full_name: str, ref: str, max_bytes: int) -> bytes | None:
        waiting, self._archive = self._archive, None
        found = waiting.result() if waiting else None
        return found[1] if found and found[0] == ref else self._github.get_archive(full_name, ref, max_bytes)

    def __getattr__(self, name: str) -> Any:
        found = getattr(self._github, name)
        if not name.startswith("get_") or not callable(found):
            return found

        def read(*args: Any, **given: Any) -> Any:
            waiting = self._answers.pop(_key(name, args, given), None)
            return waiting.result() if waiting else found(*args, **given)

        return read

    def close(self) -> None:
        self._answers.clear()
        self._pool.shutdown(wait=False, cancel_futures=True)


def read_ahead(github: Any, full_name: str, branch: str, cursors: dict[str, str], known_commit: str | None) -> ReadAhead:
    """Starts every long read of an analysis. The arguments match the calls in github_sync.py and source_analysis.py."""
    ahead, limits = ReadAhead(github), settings.sync_limits

    def since(kind: str) -> dict[str, str]:
        return {"since": cursors[kind]} if cursors.get(kind) else {}

    ahead.expect("get_repository_issues", full_name, limit=limits["issues"], **since("issues"))
    ahead.expect("get_pull_requests", full_name, limit=limits["pull_requests"], **since("pull_requests"))
    if limits["comments"]:
        ahead.expect("get_repository_comments", full_name, limit=limits["comments"], since=cursors.get("comments"))
    ahead.expect_source(full_name, branch, known_commit, settings.max_archive_bytes)
    ahead.expect("get_tree", full_name, branch)
    ahead.expect("get_releases", full_name, limit=limits["releases"])
    ahead.expect("get_commits", full_name, branch, limit=limits["commits"], since=cursors.get("commits"))
    if not cursors and getattr(github, "signed_in", False):  # a first look at a busy repository also asks for everything open
        ahead.expect("get_repository_issues", full_name, state="open", limit=limits["open_issues"])
        ahead.expect("get_pull_requests", full_name, state="open", limit=limits["open_pull_requests"])
    return ahead


def each(work: Callable[[Any], Any], items: list[Any]) -> list[Any]:
    """The results in order. An error stops the rest and is raised here."""
    with ThreadPoolExecutor(READERS, thread_name_prefix="github") as pool:
        waiting = [pool.submit(work, item) for item in items]
        try:
            return [item.result() for item in waiting]
        except BaseException:
            pool.shutdown(wait=False, cancel_futures=True)
            raise
