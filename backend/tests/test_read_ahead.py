"""An analysis reads GitHub in parallel. What it finds, and what it asks for, must not change."""

import threading
import time
from collections import Counter

import pytest

from app.db.models import CodeSymbolIndex, Issue, PullRequest
from app.evaluation.sample import SampleGitHub
from app.github.ahead import ReadAhead, each
from app.github.client import GitHubRestService
from app.services import github_sync, serverless_jobs, source_analysis
from app.services.github_sync import connect_repository


def analyze(db, monkeypatch, github, ahead=True):
    monkeypatch.setattr(github_sync, "github_service", lambda: github)
    monkeypatch.setattr(source_analysis, "github_service", lambda: github)
    if not ahead:
        monkeypatch.setattr(serverless_jobs, "read_ahead", lambda real, *_: ReadAhead(real))
    repo, _ = connect_repository(db, "repoguardian-sample/parcel-tracker", github)
    job = serverless_jobs.create_analysis_job(db, repo)
    for _ in range(20):
        found = serverless_jobs.advance_rhd_job(db, job.id)
        if found["status"] in {"COMPLETED", "FAILED"}:
            break
    assert found["status"] == "COMPLETED", found
    return repo


class Counting(SampleGitHub):
    calls = None

    def _request(self, path, timeout=30):
        self.calls.append(path)
        return super()._request(path, timeout)

    def get_archive(self, full_name, ref, max_bytes):
        self.calls.append(f"archive {ref}")
        return super().get_archive(full_name, ref, max_bytes)


@pytest.fixture()
def counting(monkeypatch):
    monkeypatch.setattr(Counting, "calls", [])
    return Counting()


def test_nothing_is_asked_twice_and_the_second_look_skips_unchanged_code(db_session, monkeypatch, counting):
    repo = analyze(db_session, monkeypatch, counting)
    twice = {path: times for path, times in Counter(counting.calls).items() if times > 1 and "/commits?" not in path and not path.endswith("parcel-tracker")}
    assert not twice
    assert not serverless_jobs._ahead
    symbols = db_session.query(CodeSymbolIndex).filter_by(repository_id=repo.id).count()
    assert symbols and db_session.query(Issue).count() and db_session.query(PullRequest).count()

    counting.calls.clear()
    analyze(db_session, monkeypatch, counting)
    assert not [path for path in counting.calls if path.startswith("archive")]
    assert db_session.query(CodeSymbolIndex).filter_by(repository_id=repo.id).count() == symbols


def test_new_rules_read_unchanged_code_again(db_session, monkeypatch, counting):
    analyze(db_session, monkeypatch, counting)
    counting.calls.clear()
    monkeypatch.setattr(source_analysis, "RULES", "newer")
    analyze(db_session, monkeypatch, counting)
    assert len([path for path in counting.calls if path.startswith("archive")]) == 1


def test_an_error_arrives_where_the_answer_was_wanted():
    class Broken:
        def get_releases(self, name):
            raise ValueError(name)

    ahead = ReadAhead(Broken())
    ahead.expect("get_releases", "a/b")
    with pytest.raises(ValueError, match="a/b"):
        ahead.get_releases("a/b")
    ahead.close()


def test_each_keeps_the_order_and_works_at_the_same_time():
    together = threading.Barrier(3, timeout=5)

    def work(number):
        together.wait()
        time.sleep(0.02 * (3 - number))
        return number

    assert each(work, [0, 1, 2]) == [0, 1, 2]


@pytest.mark.parametrize("token", [None, "x"])
def test_pages_read_together_give_the_same_rows(monkeypatch, token):
    class Pages(GitHubRestService):
        def _token(self):
            return token

        def _request(self, path, timeout=30):
            page = int(path.rsplit("=", 1)[1])
            return [{"n": (page - 1) * 100 + row} for row in range(100 if page < 6 else 7 if page == 6 else 0)]

    rows = Pages()._paginate("/x", {}, 1000, keep=lambda item: item["n"] % 2 == 0)
    assert [row["n"] for row in rows] == list(range(0, 507, 2))
    assert [row["n"] for row in Pages()._paginate("/x", {}, 250)] == list(range(250))


def test_a_refresh_catches_up_on_older_pull_requests_slowly(db_session, monkeypatch, counting):
    repo = analyze(db_session, monkeypatch, counting)
    for pull in db_session.query(PullRequest).filter_by(repository_id=repo.id, state="MERGED"):
        pull.files = None
    db_session.commit()
    missing = db_session.query(PullRequest).filter_by(repository_id=repo.id, state="MERGED").count()
    assert missing > 1
    monkeypatch.setattr(github_sync, "OLDER_PER_REFRESH", 1)
    counting.calls.clear()
    analyze(db_session, monkeypatch, counting)
    assert len([path for path in counting.calls if "/files?" in path]) == 1
