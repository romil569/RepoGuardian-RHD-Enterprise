import hashlib
import hmac
import json

import pytest

from app.api.routes import github_webhook
from app.core.config import Settings, settings
from app.evaluation.sample import FULL_NAME, SampleApi, SampleGitHub
from app.services import github_sync

TOKEN = "a-long-enough-test-token"


def connect(api):
    return api.post("/api/repositories/connect", json={"repository": FULL_NAME}).json()["repository"]["id"]


def test_shipped_defaults_are_read_only(monkeypatch):
    for name in ("GITHUB_WRITE_MODE", "ENABLE_PUBLIC_WRITE_ACTIONS", "ALLOW_UNSIGNED_WEBHOOKS", "ALLOW_EXTERNAL_MODEL_FOR_PRIVATE_REPOS", "REQUIRE_HUMAN_APPROVAL"):
        monkeypatch.delenv(name, raising=False)
    defaults = Settings(_env_file=None)
    assert defaults.github_write_mode == "disabled"
    assert not defaults.enable_public_write_actions
    assert not defaults.allow_unsigned_webhooks
    assert not defaults.allow_external_model_for_private_repos
    assert defaults.require_human_approval


def test_access_token_protects_everything_except_liveness(api, monkeypatch):
    monkeypatch.setattr(settings, "api_access_token", TOKEN)
    assert api.get("/health").status_code == 200
    for path in ("/api/repositories", "/api/audit-log", "/api/system/status"):
        assert api.get(path).status_code == 401
        assert api.get(path, headers={"Authorization": "Bearer wrong"}).status_code == 401
        assert api.get(path, headers={"Authorization": f"Bearer {TOKEN}"}).status_code == 200


def test_foreign_host_names_are_refused(api):
    assert api.get("/health", headers={"Host": "attacker.example"}).status_code == 400


def test_cors_answers_only_known_origins(api):
    def origin(value):
        return api.get("/health", headers={"Origin": value}).headers.get("access-control-allow-origin")

    assert origin("http://localhost:3000") == "http://localhost:3000"
    assert origin("https://evil.example") is None


def test_security_headers_and_size_limit(api):
    headers = api.get("/health").headers
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["x-frame-options"] == "DENY"
    assert api.post("/api/rhd/query", content=b"x" * 1_000_001, headers={"Content-Type": "application/json"}).status_code == 413


def test_forwarded_header_cannot_reset_the_rate_limit(api, monkeypatch):
    monkeypatch.setattr(settings, "public_analysis_mode", True)
    monkeypatch.setattr(settings, "rate_limit_max_requests", 3)
    from app.services import rate_limit

    rate_limit._local_rate_buckets.clear()
    codes = [api.get("/api/settings/policy", headers={"X-Forwarded-For": f"10.0.0.{n}"}).status_code for n in range(5)]
    assert codes == [200, 200, 200, 429, 429]


def test_public_mode_blocks_private_repositories_and_local_tools(api, monkeypatch):
    monkeypatch.setattr(settings, "public_analysis_mode", True)
    private = SampleGitHub(api=SampleApi(private=True))
    monkeypatch.setattr(github_sync, "github_service", lambda: private)
    refused = api.post("/api/repositories/connect", json={"repository": FULL_NAME})
    assert refused.status_code in {403, 404}
    assert api.get("/api/repositories").json() == []
    assert api.post("/api/platform/tools/execute", json={"tool": "rhd_get_repository_health", "payload": {"repository_id": 1}, "approved": True}).status_code == 403
    assert api.delete("/api/repositories/1").status_code == 403


def test_a_caller_cannot_approve_its_own_tool_call(api):
    repo_id = connect(api)
    names = [tool["name"] for tool in api.get("/api/platform/tools").json()["tools"] if tool.get("requires_approval")]
    for name in names:
        response = api.post("/api/platform/tools/execute", json={"tool": name, "payload": {"repository_id": repo_id}, "approved": True})
        assert response.status_code >= 400 or response.json().get("status") != "COMPLETED"


@pytest.mark.parametrize("secret,allow,signed,expected", [(None, False, False, 401), (None, True, False, 200), ("s3cret", True, False, 401), ("s3cret", False, True, 200)])
def test_webhooks_need_a_signature(api, monkeypatch, secret, allow, signed, expected):
    monkeypatch.setattr(settings, "github_webhook_secret", secret)
    monkeypatch.setattr(settings, "allow_unsigned_webhooks", allow)
    monkeypatch.setattr(github_webhook, "job_queue", type("Queue", (), {"enqueue": lambda *a, **k: None})())
    body = json.dumps({"zen": "x", "repository": {"full_name": FULL_NAME}}).encode()
    headers = {"X-GitHub-Event": "ping", "Content-Type": "application/json"}
    if signed:
        headers["X-Hub-Signature-256"] = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    assert api.post("/api/github/webhook", content=body, headers=headers).status_code == expected


def test_conversations_are_separate_per_visitor_in_public_mode(api, monkeypatch):
    repo_id = connect(api)
    monkeypatch.setattr(settings, "public_analysis_mode", True)
    monkeypatch.setattr(settings, "rate_limit_expensive_max_requests", 1000)
    mine, other = {"X-RepoGuardian-Client": "a" * 32}, {"X-RepoGuardian-Client": "b" * 32}
    session = api.post("/api/rhd/query", json={"repository_id": repo_id, "question": "What should I fix first?"}, headers=mine).json()["session_id"]
    assert [row["id"] for row in api.get("/api/v5/conversations", headers=mine).json()["conversations"]] == [session]
    assert api.get("/api/v5/conversations", headers=other).json()["conversations"] == []
    assert api.get("/api/v5/conversations").json()["conversations"] == []
    assert api.get(f"/api/v5/conversations/{session}", headers=other).status_code == 404
    assert api.delete(f"/api/v5/conversations/{session}", headers=other).status_code == 404


def test_no_secret_reaches_the_browser(api, monkeypatch):
    secrets = {"github_token": "ghp_secretvalue", "groq_api_key": "gsk_secretvalue", "openai_api_key": "sk-secretvalue", "github_webhook_secret": "hook-secretvalue"}
    for name, value in secrets.items():
        monkeypatch.setattr(settings, name, value)
    for path in ("/api/system/status", "/api/settings/policy", "/api/platform/model-gateway", "/api/v5/capabilities", "/api/platform/deployment"):
        assert "secretvalue" not in api.get(path).text
