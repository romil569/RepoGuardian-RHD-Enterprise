import io
import json
from email.message import Message
from urllib.error import HTTPError, URLError
from urllib.request import Request

import pytest

from app.core.config import settings
from app.github import client as github
from app.services.rhd import parse_repository_input


class Scripted(github.GitHubRestService):
    """Answers requests from a list and records them."""

    def __init__(self, *answers):
        super().__init__()
        object.__setattr__(self, "answers", list(answers))
        object.__setattr__(self, "urls", [])
        object.__setattr__(self, "waits", [])

    def _open(self, request, timeout):
        self.urls.append(request.full_url)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return io.BytesIO(json.dumps(answer).encode())

    def _pause(self, seconds):
        self.waits.append(seconds)


def error(code, **headers):
    message = Message()
    for name, value in headers.items():
        message[name.replace("_", "-")] = value
    return HTTPError("https://api.github.com/x", code, "x", message, io.BytesIO(b""))


def raw_issue(number, **extra):
    return {"id": number, "number": number, "title": f"Issue {number}", "state": "open", "html_url": f"https://github.com/o/r/issues/{number}", "updated_at": "2026-01-01T00:00:00Z"} | extra


@pytest.mark.parametrize("value", ["octo/repo", " octo/repo ", "https://github.com/octo/repo", "http://github.com/octo/repo/", "github.com/octo/repo.git", "https://www.github.com/octo/repo/issues/4", "git@github.com:octo/repo.git"])
def test_common_ways_to_name_a_repository(value):
    assert parse_repository_input(value).full_name == "octo/repo"


@pytest.mark.parametrize("value", ["", "octo", "https://gitlab.com/octo/repo", "https://github.com.evil.example/octo/repo", "https://evil.example/github.com/octo/repo", "octo/../secret", "octo/..", "file:///etc/passwd", "octo/repo; rm -rf /", "http://169.254.169.254/latest/meta-data", "https://github.com@evil.example/a/b"])
def test_anything_else_is_refused(value):
    with pytest.raises(ValueError):
        parse_repository_input(value)


def test_paging_continues_until_a_short_page_and_skips_pull_requests():
    first = [raw_issue(n) for n in range(1, 100)] + [raw_issue(100, pull_request={})]
    service = Scripted(first, [raw_issue(101)])
    issues = service.get_repository_issues("o/r", limit=500)
    assert [item["number"] for item in issues] == [*range(1, 100), 101]
    assert "page=2" in service.urls[1]


def test_paging_stops_at_the_limit():
    service = Scripted([raw_issue(n) for n in range(1, 101)])
    assert len(service.get_repository_issues("o/r", limit=30)) == 30
    assert len(service.urls) == 1


def test_short_retry_after_is_respected_then_the_request_succeeds():
    service = Scripted(error(429, retry_after="3"), [raw_issue(1)])
    assert len(service.get_repository_issues("o/r")) == 1
    assert service.waits == [3.0]


def test_exhausted_rate_limit_is_not_reported_as_a_login_problem():
    service = Scripted(error(403, x_ratelimit_remaining="0", x_ratelimit_reset="1767225600"))
    with pytest.raises(github.GitHubRateLimitError, match="Try again in about 1 minute\\."):
        service.get_repository("o/r")
    assert service.waits == []


def test_server_errors_and_lost_connections_are_retried():
    service = Scripted(error(502), URLError("reset"), [raw_issue(1)])
    assert len(service.get_repository_issues("o/r")) == 1
    assert len(service.waits) == 2


def test_not_found_is_not_retried():
    service = Scripted(error(404))
    with pytest.raises(github.GitHubNotFoundError):
        service.get_repository("o/missing")
    assert len(service.urls) == 1


def test_the_token_never_leaves_for_another_host(monkeypatch):
    monkeypatch.setattr(settings, "github_token", "ghp_test_value")
    request = Request("https://api.github.com/repos/o/r/tarball/main", headers=github.GitHubRestService()._headers())
    assert request.get_header("Authorization") == "Bearer ghp_test_value"
    handler = github._ArchiveRedirect()
    followed = handler.redirect_request(request, None, 302, "", {}, "https://codeload.github.com/o/r/legacy.tar.gz/main")
    assert followed.get_header("Authorization") is None
    for target in ("https://evil.example/x", "http://codeload.github.com/x", "http://127.0.0.1/x"):
        with pytest.raises(github.GitHubServiceError):
            handler.redirect_request(request, None, 302, "", {}, target)


def test_the_reading_client_cannot_write():
    service = github.GitHubRestService()
    with pytest.raises(github.GitHubServiceError):
        service.add_issue_label("o/r", 1, "bug")
    with pytest.raises(github.GitHubServiceError):
        service.post_issue_comment("o/r", 1, "hello")


def test_features_that_are_turned_off_are_not_a_missing_repository():
    with pytest.raises(github.GitHubFeatureDisabledError):
        Scripted(error(404), {"has_pull_requests": False}).get_pull_requests("o/r")
    with pytest.raises(github.GitHubFeatureDisabledError):
        Scripted([], {"has_issues": False}).get_repository_issues("o/r")
    with pytest.raises(github.GitHubNotFoundError):
        Scripted(error(404), {"has_pull_requests": True}).get_pull_requests("o/r")
    assert Scripted([], {"has_issues": True}).get_repository_issues("o/r") == []
