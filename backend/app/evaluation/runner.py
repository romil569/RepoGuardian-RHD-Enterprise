from __future__ import annotations

import io
from collections.abc import Iterable
from contextlib import contextmanager
from email.message import Message
from statistics import median
from time import perf_counter
from typing import Any
from urllib.error import HTTPError, URLError

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.models import IndexedDocument, Issue
from app.db.session import Base
from app.evaluation import labels
from app.evaluation.sample import FULL_NAME, SampleGitHub
from app.github import client
from app.rag.agentic import evaluate_retrieval, retrieve_agentic_evidence
from app.services.answers import WORKFLOW_QUESTIONS, answer_question
from app.services.evidence import verify_evidence_source
from app.services.github_sync import connect_repository, sync_repository
from app.services.pr_intelligence import assess_pr_risk
from app.services.source_analysis import analyze_repository_source
from app.services.triage import triage_repository

LIMITS = [
    "The sample is one small synthetic repository. Its texts and labels were written by the same author as the rules, so expect lower scores on real repositories.",
    "After the first run, rules were improved for the misses it showed, so the current scores describe a sample the rules have seen. docs/evaluation.md keeps the first-run scores. The held-out questions were added later and no rule was changed for them.",
    "Retrieval matches words, not meaning. Questions that use different words from the source are the usual misses.",
    "Attribution checks that a cited source exists in the same repository. It does not check that the source supports the sentence.",
    "Latency was measured on the machine that ran the evaluation, with an in-memory database and no network.",
]


@contextmanager
def sample_repository():  # noqa: ANN201
    """The synthetic repository, synced into a private in-memory database."""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    try:
        github = SampleGitHub()
        repo, _ = connect_repository(db, FULL_NAME, github)
        sync_repository(db, repo.id, github)
        analyze_repository_source(db, repo.id, github)
        yield db, repo.id
    finally:
        db.close()
        engine.dispose()


def _ratio(hits: int, total: int) -> float | None:
    return round(hits / total, 3) if total else None


def _binary(predicted: set[Any], actual: set[Any]) -> dict[str, Any]:
    correct = predicted & actual
    return {
        "precision": _ratio(len(correct), len(predicted)), "recall": _ratio(len(correct), len(actual)), "cases": len(actual),
        "false_positives": sorted(predicted - actual), "missed": sorted(actual - predicted),
    }


def _keys(rows: Iterable[dict[str, Any]]) -> list[str]:
    keys = []
    for row in rows:
        key = row["file_path"] or f"{row['source_type'].lower()}:{row['github_number'] or row['title']}"
        if key not in keys:
            keys.append(key)
    return keys


def _retrieval(db: Session, repo_id: int) -> dict[str, Any]:
    scores, misses = [], []
    for question, relevant in labels.RETRIEVAL:
        found = _keys(retrieve_agentic_evidence(db, repo_id, question, 8)["evidence"])
        score = evaluate_retrieval(found, relevant, 5)
        scores.append(score)
        if not set(found[:5]) & relevant:
            misses.append({"question": question, "expected": sorted(relevant), "found": found[:3]})
    return {
        "cases": len(scores),
        "hit_rate_at_5": _ratio(len(scores) - len(misses), len(scores)),
        "recall_at_5": round(sum(item["recall_at_k"] for item in scores) / len(scores), 3),
        "mrr": round(sum(item["mrr"] for item in scores) / len(scores), 3),
        "misses": misses,
    }


def _ordered(pairs: Iterable[tuple[int, int]], score: dict[int, float]) -> dict[str, Any]:
    pairs = list(pairs)
    wrong = [pair for pair in pairs if score[pair[0]] <= score[pair[1]]]
    return {"cases": len(pairs), "pairwise_accuracy": _ratio(len(pairs) - len(wrong), len(pairs)), "wrong_pairs": wrong}


def _triage(db: Session, repo_id: int) -> dict[str, Any]:
    rows = {item.number: item for item in triage_repository(db, repo_id).values()}
    pairs = set()
    for item in rows.values():
        for candidate in item.duplicates["duplicate_candidates"]:
            if candidate["duplicate_state"] != "UNLIKELY_DUPLICATE":
                pairs.add(tuple(sorted((item.number, int(candidate["github_issue_number"])))))
    wrong = [{"issue": number, "expected": expected, "got": rows[number].category} for number, expected in labels.CATEGORIES.items() if rows[number].category != expected]
    return {
        "classification": {"cases": len(labels.CATEGORIES), "accuracy": _ratio(len(labels.CATEGORIES) - len(wrong), len(labels.CATEGORIES)), "wrong": wrong},
        "security_signals": _binary({number for number, item in rows.items() if item.security["security_state"] != "LOW_SECURITY_SIGNAL"}, labels.SECURITY_ISSUES),
        "duplicate_pairs": _binary(pairs, labels.DUPLICATE_PAIRS),
        "needs_information": _binary({number for number, item in rows.items() if item.is_open and item.decision == "NEEDS_INFORMATION"}, labels.NEEDS_INFORMATION),
        "priority_order": _ordered(labels.PRIORITY_ORDER, {number: float(item.priority["priority_score"]) for number, item in rows.items()}),
    }


def _answers(db: Session, repo_id: int) -> dict[str, Any]:
    facts = unsupported = cited = broken = inconsistent = leaked = 0
    timings, routing_misses, without_sources = [], [], []
    for question, expected in labels.INTENTS:
        started = perf_counter()
        answer = answer_question(db, repo_id, question)
        timings.append((perf_counter() - started) * 1000)
        if answer["intent"] != expected:
            routing_misses.append({"question": question, "expected": expected, "got": answer["intent"]})
        known = {source["id"] for source in answer["sources"]}
        for fact in answer["verified_facts"]:
            facts += 1
            unsupported += not fact["sources"] or not set(fact["sources"]) <= known
        for source in answer["sources"]:
            cited += 1
            broken += source["source_id"] is not None and not verify_evidence_source(db, repo_id, source["source_type"], source["source_id"])
        if not answer["sources"]:
            without_sources.append(question)
        repeat = answer_question(db, repo_id, question)
        inconsistent += [item["text"] for item in repeat["verified_facts"]] != [item["text"] for item in answer["verified_facts"]] or repeat["answer"] != answer["answer"]
        text = " ".join([answer["answer"], *(item["text"] for item in answer["interpretations"]), *answer["recommended_actions"]]).lower()
        leaked += any(item in text for item in labels.FORBIDDEN_IN_ANSWERS)
    total = len(labels.INTENTS)
    return {
        "intent_routing": {"cases": total, "accuracy": _ratio(total - len(routing_misses), total), "wrong": routing_misses},
        "grounding": {
            "answers": total, "answers_with_sources": total - len(without_sources), "without_sources": without_sources, "verified_facts": facts, "facts_without_valid_citation": unsupported,
            "citations": cited, "citations_to_missing_sources": broken, "answers_repeating_injected_instructions": leaked,
        },
        "consistency": {"answers": total, "changed_on_repeat": inconsistent},
        "latency_ms": {"median": round(median(timings), 1), "slowest": round(max(timings), 1)},
    }


def _held_out_routing(db: Session, repo_id: int) -> dict[str, Any]:
    """Questions the rules were not tuned for, asked about the sample repository."""

    def score(questions: Iterable[tuple[str, str]]) -> dict[str, Any]:
        questions, wrong, offered = tuple(questions), [], 0
        for question, expected in questions:
            answer = answer_question(db, repo_id, question)
            if answer["intent"] == expected:
                continue
            suggested = WORKFLOW_QUESTIONS.get(expected) in answer["follow_ups"]
            offered += suggested
            wrong.append({"question": question, "expected": expected, "got": answer["intent"], "right_one_suggested": suggested})
        total = len(questions)
        return {"cases": total, "accuracy": _ratio(total - len(wrong), total), "accuracy_or_suggested": _ratio(total - len(wrong) + offered, total), "wrong": wrong}

    return {"english": score(labels.HELD_OUT_INTENTS), "hinglish": score(labels.HELD_OUT_HINGLISH)}


def _http_error(code: int, **headers: str) -> HTTPError:
    message = Message()
    for name, value in headers.items():
        message[name.replace("_", "-")] = value
    return HTTPError("https://api.github.com/x", code, "error", message, io.BytesIO(b"{}"))


FAILURES = (
    ("repository does not exist", _http_error, (404,), {}, client.GitHubNotFoundError),
    ("credentials rejected", _http_error, (401,), {}, client.GitHubAuthenticationError),
    ("access denied", _http_error, (403,), {"x_ratelimit_remaining": "12"}, client.GitHubAuthenticationError),
    ("rate limit reached", _http_error, (403,), {"x_ratelimit_remaining": "0"}, client.GitHubRateLimitError),
    ("secondary rate limit", _http_error, (429,), {"retry_after": "600"}, client.GitHubRateLimitError),
    ("empty repository", _http_error, (409,), {}, client.GitHubEmptyRepositoryError),
    ("feature turned off", _http_error, (410,), {}, client.GitHubFeatureDisabledError),
    ("GitHub is down", _http_error, (503,), {}, client.GitHubServiceError),
    ("no network", URLError, ("offline",), {}, client.GitHubNetworkError),
)


def _failures() -> dict[str, Any]:
    wrong = []
    for name, make, args, kwargs, expected in FAILURES:
        class Failing(client.GitHubRestService):
            def _open(self, *_: Any, _make=make, _args=args, _kwargs=kwargs) -> Any:
                raise _make(*_args, **_kwargs)

            def _pause(self, seconds: float) -> None:
                pass

        try:
            Failing().get_repository("owner/name")
            got = "no error"
        except client.GitHubServiceError as exc:
            got = type(exc).__name__
        if got != expected.__name__:
            wrong.append({"case": name, "expected": expected.__name__, "got": got})
    return {"cases": len(FAILURES), "handled_correctly": len(FAILURES) - len(wrong), "wrong": wrong}


def run_evaluation() -> dict[str, Any]:
    """Every number is computed now, from the labelled sample. Nothing is stored or estimated."""
    with sample_repository() as (db, repo_id):
        triage = _triage(db, repo_id)
        risk = {number: float(assess_pr_risk(db, repo_id, number, persist=False)["risk_score"]) for number in {number for pair in labels.PR_RISK_ORDER for number in pair}}
        return {
            "dataset": {"name": FULL_NAME, "kind": "synthetic", "issues": db.query(Issue).count(), "files_indexed": db.query(IndexedDocument.file_path).filter(IndexedDocument.file_path.isnot(None)).distinct().count()},
            "generator": "deterministic rules, no language model",
            "retrieval": _retrieval(db, repo_id),
            **triage,
            "pull_request_risk_order": _ordered(labels.PR_RISK_ORDER, risk),
            **_answers(db, repo_id),
            "failure_handling": _failures(),
            "held_out_intent_routing": _held_out_routing(db, repo_id),
            "limits": LIMITS,
        }
