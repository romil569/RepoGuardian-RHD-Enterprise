"""The report: labels, sources, hidden secrets, history, export and import."""

from __future__ import annotations

import copy
import time
from datetime import UTC, datetime

import pytest
import sqlalchemy as sa

from app.db.models import Issue, SavedReport
from app.evaluation.sample import FULL_NAME
from app.services import report as reports
from app.services.report import SCHEMA, build_report

LABELS = {"fact", "interpretation", "hypothesis", "unknown"}


@pytest.mark.parametrize(("path", "key"), [("MIT-LICENSE", "license"), ("docs/developers/contributing.md", "contributing"), ("docs/release-notes.md", "changelog"), ("CONTRIBUTING", "contributing")])
def test_project_files_under_less_common_names_are_found(path, key):
    from app.services.source_analysis import _hygiene

    assert _hygiene([path])[key] == path and _hygiene(["src/release_notes.py", "src/mit-license/view.py"])[key] is None


def test_import_counts_do_not_claim_more_than_was_read():
    from app.services.assessments import hub_name

    assert hub_name("middleware/basic_auth.go") == "the Go package middleware" and hub_name("src/a.ts") == "src/a.ts"


def analyze(api):
    started = api.post("/api/v5/repositories/analyze", json={"repository": FULL_NAME}).json()
    for _ in range(100):
        job = api.get(f"/api/v5/jobs/{started['job_id']}").json()
        if job["status"] in {"COMPLETED", "FAILED"}:
            assert job["status"] == "COMPLETED", job["error"]
            return started["repository"]["id"]
        time.sleep(0.1)
    raise AssertionError("the analysis did not finish")


def statements(report):
    return [row for part in report["sections"] for row in part["statements"]]


def test_every_statement_has_a_label_and_a_source_that_exists(sample):
    db, repo_id = sample
    report = build_report(db, repo_id)
    rows, known = statements(report), {source["id"] for source in report["sources"]}
    assert len(rows) > 15 and {row["label"] for row in rows} == LABELS
    assert all(row["sources"] and set(row["sources"]) <= known for row in rows if row["label"] != "unknown")
    assert all(str(source["source_url"]).startswith("https://github.com/") for source in report["sources"])
    assert len({row["id"] for row in rows}) == len(rows)
    assert reports.missing_sources(db, repo_id, report) == []
    assert report["counts"]["possible"] == sum(row["label"] in reports.POSSIBLE for row in rows)
    assert {item["because"] for item in report["recommendations"]} <= {row["id"] for row in rows}


def test_judgments_are_never_called_facts(sample):
    db, repo_id = sample
    for row in statements(build_report(db, repo_id)):
        if any(phrase in row["text"] for phrase in ("priority:", " risk:", "seems to", "may be", "may describe", "looks sensitive")):
            assert row["label"] in reports.POSSIBLE, row


@pytest.mark.parametrize(
    ("title", "factors", "weak"),
    [
        ("Fix the parser", [("changes code without changing any test", "files"), ("26 other files import the changed code", "imports")], True),
        ("docs: fix typos", [("changes authentication or permissions", "files")], True),
        ("Fix the login", [("changes authentication or permissions", "files")], False),
        ("Rewrite", [("very large change (3000 lines in 9 files)", "size")], False),
    ],
)
def test_a_thin_reason_is_no_risk(title, factors, weak):
    item = {"title": title, "basis": "changed_files", "changed_files": [{"path": "src/a.py"}], "changed_file_count": 1, "factors": [{"reason": reason, "basis": basis} for reason, basis in factors]}
    assert bool(reports._weak_risk(item)) is weak


def test_a_change_to_tests_only_is_no_risk():
    item = {"title": "Split the tests", "basis": "changed_files", "changed_files": [{"path": "tests/a.rs"}, {"path": "docs/b.md"}], "changed_file_count": 2, "factors": [{"reason": "very large change", "basis": "size"}]}
    assert reports._weak_risk(item)


def test_only_reports_with_the_same_title_are_shown_as_duplicates(sample):
    """Pairs that only sound alike were the statements that were wrong most often."""
    db, repo_id = sample
    report = build_report(db, repo_id)
    assert not any(row["id"].startswith("duplicates") for row in statements(report))
    assert any(item["reason"] == "possible duplicates that only sound alike" and item["count"] for item in report["left_out"])
    assert "similar reports exist" not in str(report) and "reading can start" not in str(report)
    issues = {issue.github_issue_number: issue for issue in db.query(Issue).filter(Issue.repository_id == repo_id, Issue.github_issue_number.in_([9, 10]))}
    issues[10].title, issues[10].last_synced_at = issues[9].title.upper() + "!", datetime.now(UTC)
    db.commit()
    assert any("#9, #10" in row["text"] and row["label"] == "hypothesis" for row in statements(build_report(db, repo_id)))


def test_possible_statements_are_apart_from_facts(sample):
    db, repo_id = sample
    for part in reports.to_markdown(build_report(db, repo_id)).split("\n## ")[1:]:
        facts, _, possible = part.partition("### Possible. Check this yourself")
        assert "**Interpretation:**" not in facts and "**Hypothesis:**" not in facts and "**Fact:**" not in possible


@pytest.mark.parametrize(
    ("text", "state"),
    [
        ("Neither is a regression; both reproduce on main.", "NO_RELEASE_CORRELATION"),
        ("I realize that fixing this would cause a regression, so make it an option.", "NO_RELEASE_CORRELATION"),
        ("This is a regression, it used to work.", "POSSIBLE_POST_RELEASE_REGRESSION"),
    ],
)
def test_a_regression_that_is_denied_is_not_reported(text, state):
    from app.services.issue_analysis import release_regression

    assert release_regression(Issue(title="Options are lost", body=text, labels=[]), [])["regression_state"] == state


@pytest.mark.parametrize(
    ("text", "high"),
    [
        ("Could the order of directory traversal be a setting?", False),
        ("The value TOKEN=12345 is present but not visible.", False),
        ("The API token is visible in the logs.", True),
        ("A directory traversal vulnerability lets anyone read /etc/passwd.", True),
    ],
)
def test_ordinary_words_are_not_security_reports(text, high):
    from app.services.issue_analysis import analyze_security

    assert (analyze_security(Issue(title="Question", body=text, labels=[]))["security_state"] != "LOW_SECURITY_SIGNAL") is high


def test_files_are_read_as_their_names_say():
    from app.services.source_analysis import _hygiene, _resolve_js, _todos

    assert _hygiene(["LICENSE-MIT", "LICENSE-APACHE"])["license"] and _hygiene(["src/license.py"])["license"] is None
    assert _resolve_js("tests/a.test.js", "../", {"index.js"}) == "index.js"
    text = {"a.rs": 'let colors = "*TODO.txt=1:*TODO=1";\n// TODO: one\nx(); // FIXME two\n'}
    assert _todos(text)["count"] == 2


def test_reply_speed_ignores_issues_whose_first_answer_was_not_read(sample):
    from app.db.models import Comment, Repository
    from app.services.advanced_intelligence import first_response_hours

    db, repo_id = sample
    issues = db.query(Issue).filter_by(repository_id=repo_id).all()
    everything = first_response_hours(db, repo_id, issues)
    repo = db.get(Repository, repo_id)
    repo.sync_state = {**(repo.sync_state or {}), "coverage": {"comments": {"limit": 500, "limit_reached": True}}}
    newest = max(issue.created_at for issue in issues)
    for comment in db.query(Comment).filter_by(repository_id=repo_id):
        comment.created_at = comment.updated_at = newest.replace(year=newest.year + 1)
    db.commit()
    assert everything and first_response_hours(db, repo_id, issues) == []


def test_the_readme_that_counts_is_the_one_at_the_top():
    from app.services.source_analysis import _readme_summary

    page = '> note\n\n<h3 align="center">Sponsors</h3>\n<a\n  href="https://x.test/?a=1"\n  style="padding: 10px; display: inline-block"\n  target="_blank"\n>\n<img\n  width="90"\n/>\n</a>\n\nTool is a promise based client for the browser and for the server, with few parts.\n'
    page = page.replace("Tool is", "We are passionate about open source, so scan your dependencies with our product.\n\n[ci]: https://ci.test\n\nTool is")
    assert _readme_summary({"README.markdown": page, "docs/readme.md": "This directory holds the code of the documentation site only."}, "tool")["text"].startswith("Tool is")
    assert _readme_summary({"docs/readme.md": "This directory holds the code of the documentation site only."}) is None


def test_long_files_are_all_counted_and_local_crates_have_no_version():
    from app.services.source_analysis import build_profile

    texts = {f"src/f{number}.rs": "x\n" * 700 for number in range(12)} | {"src/even.rs": "x\n" * 600, "Cargo.toml": '[dependencies]\nown = { path = "../own" }\nfree = "*"\n'}
    blobs = [{"path": path, "size": len(text)} for path, text in texts.items()] + [{"path": "src/huge.rs", "size": 90_000_000}]
    profile = build_profile(blobs, texts)
    assert profile["long_files"] == 12 and len(profile["largest_files"]) == 8 and profile["too_large_to_read"] == 1
    assert [row["name"] for row in profile["manifests"][0]["dependencies"]] == ["free"]


def test_requests_and_lock_files_do_not_count_as_problems():
    from app.services.pr_intelligence import LOCK_FILE

    assert reports.REQUEST.search("[REQUEST] timeout in Prompt") and reports.REQUEST.search("Feature request: async")
    assert not reports.REQUEST.search("Cancel request by client will cause panic")
    assert LOCK_FILE.search("poetry.lock") and LOCK_FILE.search("web/package-lock.json") and not LOCK_FILE.search("src/clock.py")


def test_authors_and_schema_modules_are_not_sensitive_files():
    from app.services.pr_intelligence import AREAS

    def areas(path):
        return [name for name, _, pattern, _ in AREAS if pattern.search(path)]

    assert areas("AUTHORS.rst") == [] and areas("src/marshmallow/schema.py") == []
    assert areas("src/auth.py") and areas("app/authorization/rules.py") and areas("db/schema.rb") and areas("prisma/schema.prisma")


def test_weak_statements_are_counted_not_shown(sample):
    db, repo_id = sample
    issue = db.query(Issue).filter_by(repository_id=repo_id, state="OPEN", github_issue_number=11).one()
    issue.title, issue.body = "Clean up the notes page", "Our notes list several vulnerabilities of other tools. The page should be sorted by name and the links should be checked again."
    issue.labels, issue.last_synced_at = [], datetime.now(UTC)
    db.commit()
    report = build_report(db, repo_id)
    assert "#11 " not in str([row["text"] for row in statements(report) if row["id"].startswith("security")])
    assert report["counts"]["left_out"] == sum(item["count"] for item in report["left_out"]) >= 1


def test_a_secret_in_a_title_is_hidden(sample):
    db, repo_id = sample
    secret = "ghp_" + "c" * 36
    for issue in db.query(Issue).filter_by(repository_id=repo_id, state="OPEN"):
        issue.title = f"{secret} {issue.title}"
        issue.last_synced_at = datetime.now(UTC)  # as a new sync does, so that the triage is made again
    db.commit()
    report = build_report(db, repo_id)
    assert "[REDACTED_SECRET]" in str(report)
    assert secret not in str(report) and secret not in reports.to_markdown(report)


def test_each_analysis_is_kept_and_can_be_reopened(api):
    repo_id = analyze(api)
    analyze(api)
    history = api.get("/api/reports").json()
    assert history["total"] == 2 and {item["origin"] for item in history["items"]} == {"scan"}
    first = history["items"][1]
    before = api.get(f"/api/reports/{first['id']}").json()["report"]
    with api.factory() as db:
        for issue in db.query(Issue):
            issue.title = "changed later"
            issue.last_synced_at = datetime.now(UTC)
        db.commit()
    assert api.get(f"/api/reports/{first['id']}").json()["report"] == before
    assert "changed later" in str(api.get(f"/api/repositories/{repo_id}/report").json())
    assert api.delete(f"/api/reports/{first['id']}").status_code == 200
    assert api.get(f"/api/reports/{first['id']}").status_code == 404


def test_an_exported_report_can_be_imported(api):
    repo_id = analyze(api)
    saved = api.get("/api/reports").json()["items"][0]
    exported = api.get(f"/api/reports/{saved['id']}/export")
    assert ".json" in exported.headers["content-disposition"]
    imported = api.post("/api/reports/import", json=exported.json())
    assert imported.status_code == 200 and imported.json()["origin"] == "import" and imported.json()["repository_id"] is None
    opened = api.get(f"/api/reports/{imported.json()['id']}").json()["report"]
    assert [row["text"] for row in statements(opened)] == [row["text"] for row in statements(exported.json())]
    assert opened["counts"] == exported.json()["counts"]
    # Removing the repository removes its own reports. The imported file is a separate thing.
    assert api.delete(f"/api/repositories/{repo_id}").status_code == 200
    assert [item["origin"] for item in api.get("/api/reports").json()["items"]] == ["import"]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda data: data.pop("schema"), "not a RepoGuardian report"),
        (lambda data: data.update(schema="repoguardian-report/9"), "different version"),
        (lambda data: data["sections"][0]["statements"][0].update(label="proven"), "damaged"),
        (lambda data: data["sections"][0]["statements"][0].update(sources=[99999]), "damaged"),
        (lambda data: data["sections"][0]["statements"][0].update(text="x" * 5000), "damaged"),
        (lambda data: data["sections"].append(data["sections"][0]), "damaged"),
        (lambda data: data["repository"].update(full_name="../../etc"), "damaged"),
        (lambda data: data.update(created_at="yesterday"), "date"),
    ],
)
def test_a_bad_file_is_refused_with_a_reason(api, change, message):
    analyze(api)
    saved = api.get("/api/reports").json()["items"][0]
    data = copy.deepcopy(api.get(f"/api/reports/{saved['id']}/export").json())
    change(data)
    answer = api.post("/api/reports/import", json=data)
    assert answer.status_code == 422 and message in answer.json()["detail"]
    assert api.get("/api/reports").json()["total"] == 1


def test_an_imported_file_cannot_bring_links_secrets_or_counts_of_its_own(api):
    analyze(api)
    saved = api.get("/api/reports").json()["items"][0]
    data = api.get(f"/api/reports/{saved['id']}/export").json()
    secret = "ghp_" + "d" * 36
    urls = ["javascript:alert(1)", "https://evil.example/x", f"https://github.com/{FULL_NAME}-evil/issues/1", f"https://github.com/{FULL_NAME}@evil.example/"]
    for source, url in zip(data["sources"], urls, strict=False):
        source["source_url"] = url
    data["counts"]["fact"] = 10_000
    data["sections"][0]["statements"][0]["text"] = f"<img src=x onerror=alert(1)> {secret}"
    row = api.post("/api/reports/import", json=data).json()
    report = api.get(f"/api/reports/{row['id']}").json()["report"]
    assert [source["source_url"] for source in report["sources"][:4]] == [None] * 4
    assert secret not in str(report) and report["counts"]["fact"] < 100
    text = api.get(f"/api/reports/{row['id']}/export", params={"format": "md"}).text
    assert "<img" not in text and "javascript:" not in text and secret not in text


def test_only_the_import_accepts_a_larger_body(api):
    assert api.post("/api/reports/import", json={"schema": "x" * 1_500_000}).status_code == 422
    assert api.post("/api/reports/import", json={"schema": "x" * 5_500_000}).status_code == 413
    assert api.post("/api/rhd/query", json={"question": "x" * 1_500_000}).status_code == 413


def test_the_migration_runs_on_a_new_and_on_an_existing_table(tmp_path, monkeypatch):
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from importlib import util
    from pathlib import Path

    path = Path(__file__).parents[1] / "alembic/versions/0011_reports_and_hdr.py"
    spec = util.spec_from_file_location("migration_0011", path)
    migration = util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = sa.create_engine(f"sqlite:///{tmp_path / 'x.db'}")
    with engine.begin() as connection, Operations.context(MigrationContext.configure(connection)):
        connection.execute(sa.text("CREATE TABLE repositories (id INTEGER PRIMARY KEY)"))
        migration.upgrade()
        migration.upgrade()
        columns = {item["name"] for item in sa.inspect(connection).get_columns("saved_reports")}
        assert columns == {column.name for column in SavedReport.__table__.columns}
        migration.downgrade()
        assert "saved_reports" not in sa.inspect(connection).get_table_names()


def test_the_schema_name_is_stable():
    assert SCHEMA == "repoguardian-report/1"  # files that people exported depend on it
