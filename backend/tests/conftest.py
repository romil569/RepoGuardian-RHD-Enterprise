from __future__ import annotations

import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import close_all_sessions, sessionmaker

from app.core.config import settings
from app.db.session import Base
import app.db.models  # noqa: F401


@pytest.fixture(autouse=True)
def isolated_settings(monkeypatch, tmp_path_factory):
    """Tests never use this machine's credentials or its HDR files, and only fakes ever receive a write."""
    monkeypatch.setattr(settings, "hdr_work_dir", str(tmp_path_factory.mktemp("hdr-work")))  # deleting a repository deletes its HDR folder
    for name in ("github_token", "openai_api_key", "groq_api_key", "openrouter_api_key", "api_access_token", "github_webhook_secret"):
        monkeypatch.setattr(settings, name, None)
    from app.services import rate_limit

    rate_limit._local_rate_buckets.clear()
    monkeypatch.setattr(settings, "github_write_mode", "enabled")
    monkeypatch.setattr(settings, "ollama_base_url", "http://127.0.0.1:9")


@pytest.fixture()
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def sample():
    """The synthetic repository, fully synced: (session, repository id)."""
    from app.evaluation.runner import sample_repository

    with sample_repository() as pair:
        yield pair


@pytest.fixture()
def api(monkeypatch):
    """A test client whose database is in memory and whose GitHub is the synthetic repository."""
    from fastapi.testclient import TestClient
    from sqlalchemy.pool import StaticPool

    from app.db import session as db_module
    from app.evaluation.sample import SampleGitHub
    from app.main import create_app
    from app.services import github_sync, job_runner, source_analysis

    # TEST_POSTGRES_URL runs the same tests on an empty, disposable PostgreSQL database.
    if postgres := os.environ.get("TEST_POSTGRES_URL"):
        engine = create_engine(postgres)
        Base.metadata.drop_all(engine)
    else:
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)

    def get_test_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    github = SampleGitHub()
    for module in (github_sync, source_analysis):
        monkeypatch.setattr(module, "github_service", lambda: github)
    monkeypatch.setattr(job_runner, "SessionLocal", factory)
    app = create_app()
    app.dependency_overrides[db_module.get_db] = get_test_db
    client = TestClient(app)  # without the context manager, so no background thread starts
    client.factory = factory
    client.github = github
    yield client
    close_all_sessions()  # a session left open would block the next test's DROP TABLE on PostgreSQL
    engine.dispose()
