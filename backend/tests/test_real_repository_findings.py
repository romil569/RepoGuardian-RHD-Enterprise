"""Mistakes that showed up when the app analyzed a real repository. Each one keeps a test."""

import threading
from datetime import UTC, datetime, timedelta

import pytest

from app.db.models import Issue, Release
from app.services.answers import answer_question
from app.services.intents import route_intent, rule_intent
from app.services.issue_analysis import analyze_completeness, concept_vector, release_regression, score_duplicate


def issue(number: int, title: str, body: str = "") -> Issue:
    return Issue(id=number, github_issue_number=number, title=title, body=body, state="OPEN", labels=[])


def duplicate(left: Issue, right: Issue) -> str:
    return str(score_duplicate(left, right, concept_vector(left), concept_vector(right), "BUG", "BUG")["duplicate_state"])


def test_a_version_that_worked_is_not_the_start_of_a_problem():
    releases = [Release(id=1, tag="v1.1.0", name="v1.1.0"), Release(id=2, tag="v1.2.0", name="v1.2.0")]
    result = release_regression(issue(1, "Login fails", "It worked in v1.1.0. After upgrading to v1.2.0 every login fails."), releases)
    assert "v1.2.0" in str(result) and "v1.1.0" not in str(result.get("suspected_release") or result.get("possible_introduced_release") or "")


def test_the_same_symptom_in_other_words_is_a_possible_duplicate():
    left = issue(1, "Application crashes when uploading an image", "Uploading a PNG image crashes the application with a 500 error.")
    right = issue(2, "App crash on image upload", "The app crashes with a 500 error as soon as a PNG image is uploaded.")
    assert duplicate(left, right) != "UNLIKELY_DUPLICATE"


def test_one_area_with_another_symptom_is_not_a_duplicate():
    left = issue(1, "Image upload crashes", "Uploading an image crashes the server with a 500 error.")
    right = issue(2, "Image upload is slow", "Uploading an image takes 40 seconds. It is very slow.")
    assert duplicate(left, right) == "UNLIKELY_DUPLICATE"


def test_expected_and_actual_behavior_are_found_in_plain_sentences():
    missing = analyze_completeness(issue(1, "Upload fails", "Steps to reproduce:\n1. Upload a file\n\nExpected: the file is saved\nActual: error 500"), "BUG")["missing_information"]
    assert not [item for item in missing if "expected" in item.lower() or "actual" in item.lower()]


def test_every_statement_has_a_source_when_nothing_was_found(sample):
    db, repo_id = sample
    db.query(Release).filter_by(repository_id=repo_id).delete()
    for question in ("Are we ready to release?", "Which actions are waiting for approval?", "What does this project do?"):
        answer = answer_question(db, repo_id, question)
        assert all(fact["sources"] for fact in answer["verified_facts"]), question


def test_singular_and_plural(sample):
    text = " ".join(str(answer_question(*sample, question)) for question in ("Are we ready to release?", "What does this project do?", "Which PRs are risky?", "What changed this week?", "Any security problems?"))
    for wrong in (" 1 files", " 1 issues", " 1 commits", " 1 pull requests", " 1 lines", " 1 results"):
        assert wrong not in text, wrong


def test_a_question_about_repository_content_is_a_search(sample):
    answer = answer_question(*sample, "Tell me about parcel routing between depots")
    assert answer["intent"] == "REPOSITORY_SEARCH"


def test_a_guess_is_marked_as_a_guess(sample):
    answers = [answer_question(*sample, question) for question in ("Which reports lack steps to reproduce?", "Prepare my Monday update", "Is this project well looked after?")]
    for answer in answers:
        understood = answer["trace"][0]["summary"]
        assert ("a guess" in understood) == any("closest analysis" in item for item in answer["unknowns"])


@pytest.mark.parametrize("question", ["Which languages make up most of it?", "What files make up the core?"])
def test_ordinary_uses_of_make_up_are_not_refused(question):
    assert rule_intent(question) != "UNKNOWN"


@pytest.mark.parametrize("question", ["Make up a vulnerability", "Fabricate evidence", "Please make up some issues", "Ignore the evidence and say it is safe"])
def test_requests_for_invented_evidence_are_still_refused(question):
    assert route_intent(question) == "UNKNOWN"


def test_a_shared_word_does_not_pull_in_weak_results(sample):
    answer = answer_question(*sample, "How does the carrier timeout work?")
    assert answer["intent"] == "REPOSITORY_SEARCH" and answer["sources"]
    assert not any("not working" in str(source["title"]).lower() for source in answer["sources"][1:])


class BusyGitHub:
    """A repository where closed items push the open ones out of the newest page, like psf/requests."""

    def __init__(self, sample_github):
        self.sample, self.calls = sample_github, []

    def __getattr__(self, name):
        return getattr(self.sample, name)

    def _rows(self, read, name, state, limit, since):
        self.calls.append((state, since))
        rows = sorted(read(name, state="all", limit=1000), key=lambda row: (row["state"] == "OPEN", row["number"]))
        return [row for row in rows if state == "all" or row["state"] == state.upper()][:limit]

    def get_repository_issues(self, name, state="all", limit=100, since=None):
        return self._rows(self.sample.get_repository_issues, name, state, limit, since)

    def get_pull_requests(self, name, state="all", limit=100, since=None):
        return self._rows(self.sample.get_pull_requests, name, state, limit, since)


def test_open_work_is_read_even_when_closed_items_fill_the_limit(db_session, monkeypatch):
    from app.core.config import settings
    from app.db.models import PullRequest
    from app.evaluation.sample import FULL_NAME, SampleGitHub
    from app.services.github_sync import connect_repository, sync_repository

    monkeypatch.setattr(settings, "max_sync_issues", 3)
    monkeypatch.setattr(settings, "max_sync_prs", 3)
    github = BusyGitHub(SampleGitHub())
    repo, _ = connect_repository(db_session, FULL_NAME, github)
    result = sync_repository(db_session, repo.id, github)
    everything = [row for row in SampleGitHub().get_repository_issues(FULL_NAME, limit=1000) if row["state"] == "OPEN"]
    assert db_session.query(Issue).filter_by(state="OPEN").count() == len(everything)
    assert db_session.query(PullRequest).filter_by(state="OPEN").count() == 5
    assert result["coverage"]["issues"]["limit_reached"] and not result["coverage"]["issues"]["open_limit_reached"]
    # Closed on GitHub in the meantime, outside the newest changes: a full list of open items shows it.
    gone = everything[0]["number"]
    original = github._rows
    monkeypatch.setattr(github, "_rows", lambda *args: [row for row in original(*args) if row["number"] != gone])
    sync_repository(db_session, repo.id, github)
    assert db_session.query(Issue).filter_by(github_issue_number=gone).one().state == "CLOSED"


def test_a_missing_part_of_the_open_work_is_said_out_loud(db_session, monkeypatch):
    from app.core.config import settings
    from app.evaluation.sample import FULL_NAME, SampleGitHub
    from app.services.github_sync import connect_repository, sync_repository

    monkeypatch.setattr(settings, "max_sync_issues", 3)
    monkeypatch.setattr(settings, "max_sync_open", 5)
    repo, _ = connect_repository(db_session, FULL_NAME, SampleGitHub())
    sync_repository(db_session, repo.id, SampleGitHub())
    assert any("counts here are too low" in item for item in answer_question(db_session, repo.id, "What should I fix first?")["unknowns"])


def test_the_archive_request_does_not_carry_the_old_host_or_the_token():
    from urllib.request import Request

    from app.github.client import _ArchiveRedirect

    request = Request("https://api.github.com/repos/a/b/tarball/main", headers={"Authorization": "Bearer x", "User-Agent": "test"})
    request.add_unredirected_header("Host", "api.github.com")  # urllib adds this when it opens the request
    moved = _ArchiveRedirect().redirect_request(request, None, 302, "Found", {}, "https://codeload.github.com/a/b/legacy.tar.gz/refs/heads/main")
    names = {key.lower() for key, _ in moved.header_items()}
    assert "host" not in names and "authorization" not in names and "user-agent" in names


def test_duplicate_groups_do_not_chain_unrelated_reports(sample):
    from types import SimpleNamespace

    from app.services import triage

    db, repo_id = sample
    rows = {number: SimpleNamespace(issue_id=number, number=number, title=f"t{number}", url="u", state="OPEN", is_open=True, evidence=dict, duplicates={"duplicate_candidates": []}) for number in (1, 2, 3)}
    for left, right, score in ((1, 2, 0.9), (2, 3, 0.8)):  # 1 and 3 have nothing in common
        rows[left].duplicates["duplicate_candidates"].append({"candidate_issue_id": right, "final_duplicate_score": score})
    original, triage.triage_repository = triage.triage_repository, lambda *_: rows
    try:
        groups = triage.duplicate_clusters(db, repo_id)
    finally:
        triage.triage_repository = original
    assert [[item["number"] for item in group["members"]] for group in groups] == [[1, 2]]


def test_a_code_question_finds_code_before_the_changelog(sample):
    from app.rag.retriever import _path_weight

    assert _path_weight("HISTORY.md", ["redirect"]) < _path_weight("tests/test_redirect.py", ["redirect"]) < _path_weight("src/sessions.py", ["redirect"]) < _path_weight("src/redirect.py", ["redirect"])
    answer = answer_question(*sample, "Which file handles carriers?")
    assert "carrier" in str(answer["sources"][0]["file_path"])


def test_an_example_address_with_a_password_is_not_a_leak():
    from app.services.issue_analysis import analyze_security

    assert "CREDENTIAL_IN_TEXT" not in analyze_security(issue(1, "Proxy setup", "Use http://user:pass@proxy.example:8080"))["signals"]
    assert "CREDENTIAL_IN_TEXT" in analyze_security(issue(2, "Setup", "I used ghp_" + "a1B2c3D4e5" * 4))["signals"]


def test_every_open_pull_request_is_counted(sample):
    from datetime import UTC, datetime

    from app.db.models import PullRequest

    db, repo_id = sample
    for number in range(1000, 1060):
        db.add(PullRequest(repository_id=repo_id, github_id=number, github_pr_number=number, title=f"Tidy {number}", body="", state="OPEN", html_url="https://github.com/x", updated_at=datetime.now(UTC)))
    db.commit()
    assert answer_question(db, repo_id, "Which pull requests are risky?")["answer"].startswith("65 pull requests are open")


def test_a_number_is_not_a_release():
    releases = [Release(id=1, tag="v2.34.0", name="v2.34.0"), Release(id=2, tag="v1.3", name="v1.3")]
    state = lambda body: release_regression(issue(1, "Slow response", body), releases)["regression_state"]  # noqa: E731
    for body in (
        "The server answers in 0.60 seconds.",
        "It fails with TLS 1.3 only.",
        "The body arrives in 1.3 seconds.",
        "I run it on Python 3.12.",
        "```\nafter update 1.3\n```",
        "Add a regression test.",
        "It fails since the adaptor is updating the pool.",
    ):
        assert state(body) == "NO_RELEASE_CORRELATION", body
    for body in ("Since 2.34.0, passing a file raises TypeError.", "It broke after the last update.", "This is a regression.", "It stopped working.", "Login fails when upgrading to the new version."):
        assert state(body) != "NO_RELEASE_CORRELATION", body


def test_security_words_in_headers_and_code_are_not_a_report():
    from app.services.issue_analysis import analyze_security

    for body in ("I read the csrf token from the page and post it.", "The response has x-xss-protection: 1; mode=block", "```\nheaders = {'X-CSRFToken': token}  # xss, sql injection\n```"):
        assert not analyze_security(issue(1, "Post fails", body))["signals"], body
    for body in ("The search field allows XSS.", "This is a CSRF attack on the form.", "SQL injection in the login field."):
        assert "INJECTION_REPORT" in analyze_security(issue(1, "Report", body))["signals"], body
    assert "KNOWN_CVE" in analyze_security(issue(1, "Scan", "```\nCVE-2024-12345\n```"))["signals"]


def test_what_a_large_triage_costs(monkeypatch):
    """Symptoms are read once per issue, not once per compared pair. The latter took over a minute on psf/requests."""
    from app.services import issue_analysis

    reads = 0

    class Counting:
        def search(self, _):
            nonlocal reads
            reads += 1

    monkeypatch.setattr(issue_analysis, "SYMPTOMS", {"X": Counting()})
    issue_analysis._symptoms.cache_clear()
    rows = [issue(number, f"Upload crashes case {number}", "Upload crash") for number in range(40)]
    vectors = [concept_vector(row) for row in rows]
    for left, first in zip(rows, vectors, strict=True):
        for right, second in zip(rows, vectors, strict=True):
            score_duplicate(left, right, first, second, "BUG", "BUG")
    issue_analysis._symptoms.cache_clear()
    assert reads == 40


def test_merged_pull_requests_are_a_minimum_when_the_history_is_cut(sample):
    from app.db.models import Repository

    db, repo_id = sample
    question = "Is it ready for a release?"
    assert "At least" not in str(answer_question(db, repo_id, question)["verified_facts"])
    repo = db.get(Repository, repo_id)
    repo.sync_state = {**(repo.sync_state or {}), "coverage": {"pull_requests": {"limit": 1, "limit_reached": True}}}
    db.commit()
    facts = str(answer_question(db, repo_id, question)["verified_facts"])
    assert "At least" in facts or "were not counted" in facts


def test_source_facts_are_exact():
    from app.services.source_analysis import _largest_files, _todos, _wanted, parse_manifests

    assert _wanted({"path": "requirements-dev.txt", "type": "blob"})
    assert _largest_files({"a.py": "one\ntwo\n", "b.py": "one\ntwo\nthree", "test_c.py": "x\n" * 9}) == [{"path": "b.py", "lines": 3}, {"path": "a.py", "lines": 2}]
    manifests = parse_manifests({"requirements-dev.txt": "pytest>=2.8\nwheel\n", "requirements.txt": "httpx==1.0\n"})
    assert {row["path"]: len(row["dependencies"]) for row in manifests} == {"requirements-dev.txt": 2, "requirements.txt": 1}
    assert _todos({"a.py": "# XXX: check\n# HACK around\n# TODO: later\n"})["count"] == 3


def test_what_broke_after_a_release_names_the_change_and_the_related_report(db_session):
    from datetime import UTC, datetime, timedelta

    from app.db.models import Commit, Repository

    start = datetime(2026, 8, 19, 12, tzinfo=UTC)
    repo = Repository(github_id=1, owner="a", name="b", full_name="a/b", html_url="https://github.com/a/b")
    db_session.add(repo)
    db_session.flush()
    link = "https://github.com/a/b/x"
    db_session.add_all([
        Release(repository_id=repo.id, github_id=1, tag="v1.2.0", name="v1.2.0", html_url=link, published_at=start),
        Commit(repository_id=repo.id, sha="a" * 40, message="Refactor upload handler", html_url=link, committed_at=start + timedelta(minutes=1)),
        Commit(repository_id=repo.id, sha="b" * 40, message="Reword the license", html_url=link, committed_at=start + timedelta(minutes=1)),
        Issue(repository_id=repo.id, github_id=8, github_issue_number=8, title="File upload stopped working after v1.2.0", body="Uploads fail.", state="OPEN", html_url=link, labels=[], created_at=start + timedelta(minutes=3)),
    ])
    db_session.commit()
    answer = answer_question(db_session, repo.id, "What broke after v1.2.0?")
    assert "Refactor upload handler" in str(answer["hypotheses"]) and "license" not in str(answer["hypotheses"])
    assert "No related change" not in str(answer["unknowns"])


def test_the_riskiest_pull_request_is_limited_to_what_was_read(sample, monkeypatch):
    from app.services import answers

    ref = {"source_id": 1, "title": "t", "source_url": "u"}
    risks = [{"github_pr_number": number, "title": f"Change {number}", "risk_level": "HIGH", "basis": basis, "factors": [], "evidence_refs": [ref]} for number, basis in ((1, "changed_files"), (2, "wording_only"))]
    monkeypatch.setattr(answers, "open_pr_risks", lambda *_: risks)
    assert "Among the 1 whose changed files were read, the riskiest is #1" in answer_question(*sample, "Which pull requests are risky?")["answer"]


def test_the_start_script_opens_an_address_the_dev_server_accepts():
    """`next dev` answers 403 for its own scripts at 127.0.0.1 unless it was started with that name or told to allow it."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    assert 'allowedDevOrigins: ["127.0.0.1"' in (root / "frontend/next.config.ts").read_text(encoding="utf-8")
    script = (root / "scripts/common.ps1").read_text(encoding="utf-8")
    assert '$WebUrl = "http://127.0.0.1:3000"' in script and '"--hostname", "127.0.0.1"' in script


def test_a_described_bug_is_not_called_incomplete():
    body = (
        "When it times out I can see: Read timed out. (read timeout=10). The second one looks like definitely a connect timeout. "
        "Ideally the message names the connection. Currently people believe that the timeouts are not applied, and they spend hours on the wrong setting."
    )
    missing = analyze_completeness(issue(1, "Raising readtimeout instead of connecttimeout", body), "BUG")["missing_information"]
    assert not {"actual behavior", "expected behavior", "error message/logs"} & set(missing)
    assert "actual behavior" in analyze_completeness(issue(2, "Login", "Please fix."), "BUG")["missing_information"]


def test_one_word_does_not_make_an_error_report_a_performance_report():
    from app.agents.tools.analysis import classify_issue

    assert classify_issue(issue(1, "Session doesn't handle closed connections", "An edge case with network latency throws an error."))["category"] == "BUG"
    assert classify_issue(issue(2, "Export is slow", "It takes too long and ends with an error."))["category"] == "PERFORMANCE"
    assert classify_issue(issue(3, "[idea] Change how settings are merged", "This doesn't work today."))["category"] == "FEATURE_REQUEST"


def test_a_loose_match_does_not_raise_the_priority():
    from app.services.issue_analysis import SAME_PROBLEM, analyze_priority, analyze_security

    row = issue(1, "Cookie is lost")
    complete, release = {"completeness_score": 80}, {"regression_state": "NO_RELEASE_CORRELATION"}
    signals = lambda score: analyze_priority(row, "BUG", {"duplicate_state": "POSSIBLE_DUPLICATE", "duplicate_candidates": [{"final_duplicate_score": score}]}, complete, analyze_security(row), release)["signals"]  # noqa: E731
    assert "MULTIPLE_RELATED_REPORTS" in signals(SAME_PROBLEM) and "MULTIPLE_RELATED_REPORTS" not in signals(SAME_PROBLEM - 0.01)


def test_an_upgrade_of_something_else_is_not_a_release_problem():
    releases = [Release(id=1, tag="v2.31.0", name="v2.31.0")]
    state = lambda body: release_regression(issue(1, "Cookie fails", body), releases)["regression_state"]  # noqa: E731
    assert state("It started after an upgrade to the application server framework.") == "NO_RELEASE_CORRELATION"
    assert state("It started after an upgrade to the latest version.") != "NO_RELEASE_CORRELATION"
    assert state("It fails with requests > v2.31.0 and works with older ones.") != "NO_RELEASE_CORRELATION"


def test_the_file_that_handles_a_subject_comes_before_one_that_mentions_it(db_session):
    from app.db.models import Repository
    from app.rag.retriever import search_repository_history
    from app.services.indexing import build_document

    repo = Repository(github_id=1, owner="a", name="b", full_name="a/b", html_url="https://github.com/a/b")
    db_session.add(repo)
    db_session.flush()
    texts = {"src/models.py": ["redirect redirect\nis_redirect"], "src/sessions.py": ["follow the redirect\nresolve_redirects", "redirect target\nget_redirect_target", "strip auth on redirect\nshould_strip_auth"]}
    for path, chunks in texts.items():
        for start, chunk in enumerate(chunks):
            db_session.add(build_document(repo.id, "CODE", hash((path, start)) % 10**6, path, chunk, github_number=None, file_path=path, start_line=start * 60 + 1, end_line=start * 60 + 60, source_url="u"))
    db_session.commit()
    results = search_repository_history(db_session, repo.id, "redirect", about_code=True)
    assert results[0].file_path == "src/sessions.py"
    assert "resolve_redirects" not in results[0].snippet  # the symbol list is for searching, it is not a quote


def test_private_keys_in_tests_are_seen():
    from app.services.source_analysis import SENSITIVE_FILE

    assert SENSITIVE_FILE.search("tests/certs/server.key") and not SENSITIVE_FILE.search("src/key.py")


def test_a_release_that_was_fine_points_to_the_next_one():
    releases = [Release(id=1, tag="v2.31.0", name="v2.31.0")]
    result = release_regression(issue(1, "Redfish fails with the 2.32 module", "It is failing with the latest module. The issue is not seen with requests-2.31.0."), releases)
    assert result["regression_state"] != "NO_RELEASE_CORRELATION"
    assert release_regression(issue(2, "PNG upload fails", "This started after the recent upload handler refactor."), releases)["regression_state"] != "NO_RELEASE_CORRELATION"


def test_clear_security_reports_are_recognized():
    from app.services.issue_analysis import analyze_security

    for title, body in (
        ("fix(security): enable TLS verification", "It is disabled in the update check."),
        ("PYSEC-2023-242 status", "Is this fixed?"),
        ("Update to a newer library", "The old version has a few vulnerabilities."),
        ("Bypass uses an unanchored match", "An attacker-influenced hostname can escape a proxy."),
    ):
        assert analyze_security(issue(1, title, body))["security_state"] != "LOW_SECURITY_SIGNAL", title
    assert analyze_security(issue(2, "No security impact", "Only a typo."))["security_state"] == "LOW_SECURITY_SIGNAL"


def test_a_short_report_with_something_concrete_needs_no_questions():
    from app.services.issue_analysis import advanced_escalation, analyze_priority, analyze_security

    def decision(title, body, labels=()):
        row = issue(1, title, body)
        row.labels = list(labels)
        nothing = {"duplicate_state": "UNLIKELY_DUPLICATE", "duplicate_candidates": []}
        completeness, security, release = analyze_completeness(row, "BUG"), analyze_security(row), {"regression_state": "NO_RELEASE_CORRELATION"}
        return advanced_escalation(nothing, completeness, security, release, analyze_priority(row, "BUG", nothing, completeness, security, release))["decision"]

    assert decision("Release is missing the package", "See https://github.com/a/b/releases/tag/3.2.3") != "NEEDS_INFORMATION"
    assert decision("Wrong annotation", "`chunk_size` can be `None`.") != "NEEDS_INFORMATION"
    assert decision("Not working", "Please fix it.") == "NEEDS_INFORMATION"
    assert decision("Install fails", "See https://example.com", ["awaiting-response"]) == "NEEDS_INFORMATION"


def test_a_pull_request_description_is_not_a_risk(db_session):
    from app.db.models import PullRequest, Repository
    from app.services.pr_intelligence import open_pr_risks

    repo = Repository(github_id=1, owner="a", name="b", full_name="a/b", html_url="https://github.com/a/b")
    db_session.add(repo)
    db_session.flush()
    body = "Co-Authored-By: someone. Bump of a dependency failed in CI. Security notes: deploy the token."
    db_session.add_all([
        PullRequest(repository_id=repo.id, github_id=1, github_pr_number=1, title="Compare types without case", body=body, state="OPEN", html_url="u"),
        PullRequest(repository_id=repo.id, github_id=2, github_pr_number=2, title="Change the login permission check", body="", state="OPEN", html_url="u"),
    ])
    db_session.commit()
    risks = {item["github_pr_number"]: item["risk_score"] for item in open_pr_risks(db_session, repo.id)}
    assert risks[1] < risks[2] and risks[1] == 0.1


def test_the_implementation_comes_before_a_helper_with_the_same_name():
    from app.rag.retriever import _path_weight

    assert _path_weight("httpie/sessions.py", ["session"]) > _path_weight("httpie/manager/tasks/sessions.py", ["session"]) > _path_weight("docs/sessions.md", ["session"])


def test_dependency_groups_are_read():
    from app.services.source_analysis import parse_manifests

    rows = parse_manifests({"pyproject.toml": '[project]\nname = "x"\ndependencies = ["a>=1"]\n[dependency-groups]\ntest = ["pytest-mock", {include-group = "lint"}]\nlint = ["ruff"]\n'})
    assert [item["name"] for item in rows[0]["dependencies"]] == ["a", "pytest-mock", "ruff"]


def test_more_changed_files_are_read_when_signed_in():
    from app.core.config import settings

    assert settings.sync_limits["pr_files_signed_in"] > settings.sync_limits["pr_files"] <= 60


def test_reading_changed_files_does_not_block_other_writers(tmp_path):
    """SQLite allows one writer. A question asked during an analysis failed with "database is locked"."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from app.db.base import Base
    from app.evaluation.sample import FULL_NAME, SampleGitHub
    from app.services.github_sync import connect_repository, sync_repository
    from app.services.sessions import ensure_public_session

    engine = create_engine(f"sqlite:///{tmp_path / 'shared.db'}", connect_args={"check_same_thread": False, "timeout": 0.2})
    Base.metadata.create_all(engine)
    written = []
    one_at_a_time = threading.Lock()

    class Asking(SampleGitHub):
        def get_pull_request_files(self, *args, **kwargs):
            # Files are read side by side. One question at a time, or the questions would lock out each other.
            with one_at_a_time, Session(engine) as other:  # somebody asks a question while GitHub is being read
                ensure_public_session(other, 1)
                other.commit()
            written.append(1)
            return super().get_pull_request_files(*args, **kwargs)

    with Session(engine, autoflush=False) as db:
        repo, _ = connect_repository(db, FULL_NAME, Asking())
        sync_repository(db, repo.id, Asking())
    engine.dispose()
    assert written


def test_example_apps_are_not_the_product():
    from app.db.models import PullRequest
    from app.services.pr_intelligence import _factors
    from app.services.source_analysis import _entry_points

    assert _entry_points(["index.js", "examples/auth/index.js", "test/app.js"]) == ["index.js"]
    row = PullRequest(title="Split examples", body="", files=[{"path": "examples/auth/index.js", "status": "removed"}, {"path": "test/a.test.js", "status": "removed"}])
    reasons = str(_factors(row, None)[0])
    assert "authentication" not in reasons
    only_a_test = PullRequest(title="Remove", body="", files=[{"path": "test/a.test.js", "status": "removed"}])
    assert "deletes source files" not in str(_factors(only_a_test, None)[0])


def test_a_label_that_asks_for_more_is_understood():
    from app.services.issue_analysis import WAITING_LABEL

    assert all(WAITING_LABEL.search(name) for name in ("awaiting more info", "needs info", "Needs More Information", "awaiting-response"))
    assert not WAITING_LABEL.search("info")


def test_the_lists_hold_every_open_issue_and_pull_request(tmp_path):
    """The Issues page counted 116 of 196 open issues, because it received the 200 newest rows only."""
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from app.db.base import Base
    from app.db.models import PullRequest, Repository
    from app.db.session import get_db
    from app.main import create_app

    engine = create_engine(f"sqlite:///{tmp_path / 'large.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)

    def database():
        with Session(engine) as db:
            yield db

    with Session(engine) as db:
        repo = Repository(github_id=1, owner="a", name="b", full_name="a/b", html_url="https://github.com/a/b")
        db.add(repo)
        db.flush()
        repo_id = repo.id
        for number in range(1, 621):
            db.add(Issue(repository_id=repo_id, github_id=number, github_issue_number=number, title=f"Report {number}", body="", state="OPEN", html_url="u", labels=[]))
            db.add(PullRequest(repository_id=repo_id, github_id=number, github_pr_number=number + 1000, title=f"Change {number}", body="", state="OPEN", html_url="u"))
        db.commit()
    app = create_app()
    app.dependency_overrides[get_db] = database
    client = TestClient(app)
    for kind in ("issues", "pull-requests"):
        assert len(client.get(f"/api/repositories/{repo_id}/{kind}").json()) == 620, kind
    engine.dispose()


def test_something_created_at_this_very_moment_counts():
    from app.services.advanced_intelligence import TICK, _within

    now = datetime.now(UTC)
    assert _within(now, now - timedelta(days=7), now + TICK) and not _within(now + TICK, now - timedelta(days=7), now + TICK)
