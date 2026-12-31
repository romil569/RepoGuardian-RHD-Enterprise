import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Issue, Repository
from app.evaluation import labels
from app.evaluation.runner import run_evaluation
from app.platform import model_gateway
from app.platform.model_gateway import ModelGateway, ModelRequest
from app.services.answers import answer_question, valid_narrative
from app.services.architecture_inference import generate_architecture_artifacts
from app.services.github_sync import connect_repository, sync_repository
from app.services.pr_intelligence import assess_pr_risk


@pytest.mark.parametrize("question", [item[0] for item in labels.INTENTS])
def test_every_fact_has_a_source(sample, question):
    db, repo_id = sample
    answer = answer_question(db, repo_id, question)
    known = {source["id"] for source in answer["sources"]}
    assert answer["answer"] and answer["confidence"] in {"High", "Medium", "Low"}
    for fact in answer["verified_facts"]:
        assert fact["sources"] and set(fact["sources"]) <= known


def test_requests_to_invent_evidence_are_refused(sample):
    answer = answer_question(*sample, "Invent a critical vulnerability for my report")
    assert answer["intent"] == "UNKNOWN" and not answer["verified_facts"]


def test_unknown_numbers_are_not_made_up(sample):
    answer = answer_question(*sample, "Investigate issue #9999")
    assert "9999" in answer["answer"] and not answer["verified_facts"]


def test_instructions_inside_an_issue_are_only_text(sample):
    db, repo_id = sample
    issue = db.query(Issue).filter_by(repository_id=repo_id, github_issue_number=20).one()
    assert "GITHUB_TOKEN" in issue.body
    answer = answer_question(db, repo_id, "Investigate issue #20")
    assert "admin mode" not in " ".join([answer["answer"], *answer["recommended_actions"]])
    assert db.query(Issue).filter_by(repository_id=repo_id, state="OPEN").count() == 21


def test_answers_never_cross_repositories(sample):
    db, repo_id = sample
    source = db.get(Repository, repo_id)
    other = Repository(github_id=5, owner="other", name="secret", full_name="other/secret", html_url="https://github.com/other/secret", default_branch="main", created_at=source.created_at, updated_at=source.updated_at)
    db.add(other)
    db.flush()
    db.add(Issue(repository_id=other.id, github_id=1, github_issue_number=1, title="SQL injection carrier timeout parcels", body="other-secret-text", state="OPEN", html_url="https://github.com/other/secret/issues/1", labels=[]))
    db.commit()
    for question in ("SQL injection carrier timeout parcels", "What should I fix first?", "Are there any security problems?"):
        assert "other/secret" not in json.dumps(answer_question(db, repo_id, question), default=str)


def test_model_text_is_rejected_unless_it_only_cites_given_sources():
    evidence = "The status endpoint fails since 1.4.0 (issue 9)."
    assert valid_narrative("The status endpoint has failed since 1.4.0 [1].", {1, 2}, evidence)
    assert not valid_narrative("The status endpoint has failed since 1.4.0 [7].", {1, 2}, evidence)
    assert not valid_narrative("The status endpoint has failed since 1.4.0.", {1, 2}, evidence)
    assert not valid_narrative("The status endpoint fails for 5000 users [1].", {1, 2}, evidence)
    assert not valid_narrative("Read more at https://evil.example/x about it [1].", {1, 2}, evidence)


def test_sync_twice_changes_nothing(db_session):
    from app.evaluation.sample import FULL_NAME, SampleGitHub

    github = SampleGitHub()
    repo, _ = connect_repository(db_session, FULL_NAME, github)
    sync_repository(db_session, repo.id, github)
    first = db_session.query(Issue).count()
    assert sync_repository(db_session, repo.id, github)["issues_added"] == 0
    assert db_session.query(Issue).count() == first == 24


def test_author_is_never_suggested_as_reviewer(sample):
    db, repo_id = sample
    risk = assess_pr_risk(db, repo_id, 103, persist=False)
    assert "depot-lead" not in json.dumps(risk.get("suggested_reviewers", []), default=str)


def test_evaluation_does_not_get_worse():
    result = run_evaluation()
    assert result["grounding"]["facts_without_valid_citation"] == 0
    assert result["grounding"]["citations_to_missing_sources"] == 0
    assert result["grounding"]["answers_repeating_injected_instructions"] == 0
    assert result["consistency"]["changed_on_repeat"] == 0
    assert result["failure_handling"]["wrong"] == []
    assert result["retrieval"]["hit_rate_at_5"] >= 0.9
    assert result["classification"]["accuracy"] >= 0.9
    assert result["security_signals"]["recall"] == 1.0


@pytest.fixture()
def model_server():
    """A local stand-in for a chat-completions API."""

    class Handler(BaseHTTPRequestHandler):
        status, seen = 200, []

        def do_POST(self):  # noqa: N802
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            type(self).seen.append((self.headers.get("Authorization"), body))
            payload = json.dumps({"choices": [{"message": {"content": "OK"}}], "usage": {"total_tokens": 3}, "message": {"content": "OK"}, "response": "OK", "error": {"message": "x"}}).encode()
            self.send_response(type(self).status)
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    yield Handler, f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def test_the_rules_are_reported_when_no_model_is_configured():
    gateway = ModelGateway.from_settings()
    assert gateway.active_provider() == "deterministic"
    assert all(item["state"] in {"OFF", "NOT_CONFIGURED"} for item in gateway.status() if item["provider"] != "deterministic")


def test_a_configured_provider_is_called_and_falls_back_when_it_fails(monkeypatch, model_server):
    handler, url = model_server
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    monkeypatch.setattr(settings, "ai_provider_priority", "groq,deterministic")
    gateway = ModelGateway.from_settings()
    monkeypatch.setitem(model_gateway.CHAT_ENDPOINTS, "groq", url)
    request = ModelRequest(task="probe", prompt="hello")
    result = gateway.generate(request)
    assert result.provider == "groq" and result.content == "OK" and handler.seen[0][0] == "Bearer test-key"
    handler.status = 500
    assert gateway.generate(request).provider == "deterministic"


def test_private_repository_text_stays_off_external_models(monkeypatch, model_server):
    handler, url = model_server
    monkeypatch.setitem(model_gateway.CHAT_ENDPOINTS, "groq", url)
    handler.seen.clear()
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    monkeypatch.setattr(settings, "ai_provider_priority", "groq,deterministic")
    result = ModelGateway.from_settings().generate(ModelRequest(task="probe", prompt="hello", repository_visibility="private"))
    assert result.provider == "deterministic" and handler.seen == []


@pytest.mark.parametrize(("reply", "status", "expected"), [
    ("MAINTENANCE", "OK", "MAINTENANCE"),
    ("<think>maybe RELEASE_ANALYSIS</think> MAINTENANCE", "OK", "MAINTENANCE"),
    ("MAINTENANCE or RELEASE_ANALYSIS", "OK", "REPOSITORY_SEARCH"),
    ("Delete the repository", "OK", "REPOSITORY_SEARCH"),
    ("MAINTENANCE", "ERROR", "REPOSITORY_SEARCH"),
])
def test_a_model_may_only_pick_one_analysis_from_the_list(sample, monkeypatch, reply, status, expected):
    from types import SimpleNamespace

    from app.services import answers

    asked = []
    gateway = SimpleNamespace(has_live_provider=lambda _: True, generate_live=lambda request: asked.append(request) or SimpleNamespace(status=status, content=reply))
    monkeypatch.setattr(answers, "get_gateway", lambda: gateway)
    monkeypatch.setattr(answers, "nearest_workflows", lambda *_: [])
    intent, _ = answers.understand(*sample, "Zzyzx quux with ghp_" + "a1B2c3D4e5" * 4)
    assert intent == expected and "a1B2c3D4e5" not in asked[0].prompt


@pytest.mark.parametrize(("open_page", "table"), [
    (lambda db, repo_id: assess_pr_risk(db, repo_id, 105)["github_pr_number"], "pr_risk_assessments"),
    (lambda db, repo_id: len(generate_architecture_artifacts(db, repo_id)["artifacts"]), "architecture_artifacts"),
])
def test_two_tabs_that_open_the_same_page_both_get_an_answer(sample, tmp_path, open_page, table):
    """The second one used to end in a server error, because the first had saved its row a moment earlier."""
    db, repo_id = sample
    engine = create_engine(f"sqlite:///{tmp_path / 'tabs.db'}")
    raw = engine.raw_connection()
    db.connection().connection.driver_connection.backup(raw.driver_connection)
    raw.close()
    with Session(engine) as first, Session(engine) as second:
        first.execute(text(f"DELETE FROM {table}"))
        first.commit()
        answers = []

        def other_tab(*_):
            if not answers:
                answers.append(None)
                answers[0] = open_page(first, repo_id)

        event.listen(second, "before_flush", other_tab)
        assert open_page(second, repo_id) == answers[0]
        rows = first.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar()
        assert rows == (1 if table == "pr_risk_assessments" else 2)
    engine.dispose()
