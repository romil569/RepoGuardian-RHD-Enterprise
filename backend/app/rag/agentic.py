"""Query planning, retrieval and grounding checks for one repository."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import asdict, dataclass
from enum import StrEnum
from math import log2

from sqlalchemy.orm import Session

from app.db.models import Issue, PullRequest, Release
from app.rag.retriever import SearchResult, search_repository_history
from app.services.evidence import verify_evidence_source
from app.services.issue_analysis import GENERIC
from app.services.text import snippet, tokenize

MIN_RELEVANCE = 0.12


class RetrievalStrategy(StrEnum):
    BM25 = "BM25"
    TFIDF = "TFIDF"
    CODE = "CODE"
    RECENT = "RECENT"
    RELEASE = "RELEASE"
    PR = "PR"
    ISSUE = "ISSUE"


@dataclass(frozen=True)
class QueryPlan:
    intent: str
    strategies: list[RetrievalStrategy]
    max_candidates: int = 24
    reason_codes: tuple[str, ...] = ()
    boosts: dict[str, float] | None = None
    about_code: bool = False


def _mentions(text: str, *patterns: str) -> bool:
    return any(re.search(rf"\b(?:{pattern})", text) for pattern in patterns)


def plan_query(question: str) -> QueryPlan:
    """Choose which kinds of evidence to favour. Every plan starts from both lexical rankers."""
    from app.services.intents import is_code_question, route_intent

    text = question.lower()
    strategies = [RetrievalStrategy.BM25, RetrievalStrategy.TFIDF]
    reasons = ["lexical_baseline"]
    boosts: dict[str, float] = {}
    if _mentions(text, r"releases?\b", r"regress", r"v\d+\.", r"broke\b", r"changelog"):
        strategies += [RetrievalStrategy.RELEASE, RetrievalStrategy.PR, RetrievalStrategy.RECENT]
        boosts |= {"release": 1.5, "pull_request": 1.2}
        reasons.append("release_temporal_context")
    if _mentions(text, r"prs?\b", r"pull requests?", r"blast radius", r"merged?\b"):
        strategies.append(RetrievalStrategy.PR)
        boosts["pull_request"] = 1.5
        reasons.append("change_context")
    about_code = is_code_question(question) and not _mentions(text, r"tests?\b", r"changelog", r"history", r"issues?\b", r"tickets?\b", r"prs?\b", r"pull requests?")
    if about_code or _mentions(text, r"code\b", r"functions?\b", r"class(?:es)?\b", r"files?\b", r"modules?\b", r"implement", r"where is", r"how does", r"defined", r"stack ?trace"):
        strategies.append(RetrievalStrategy.CODE)
        boosts |= {"code": 2.0, "doc": 1.0}
        reasons.append("code_context")
    if _mentions(text, r"issues?\b", r"bugs?\b", r"reports?\b", r"duplicates?\b"):
        strategies.append(RetrievalStrategy.ISSUE)
        boosts["issue"] = 1.4
        reasons.append("issue_context")
    if _mentions(text, r"recent", r"latest", r"this week", r"what changed", r"lately"):
        strategies.append(RetrievalStrategy.RECENT)
        reasons.append("recency_context")
    return QueryPlan(route_intent(question), list(dict.fromkeys(strategies)), reason_codes=tuple(reasons), boosts=boosts, about_code=about_code)


SCAFFOLDING = re.compile(r"\b(?:which|what|where|how|files?|functions?|class(?:es)?|modules?|code|handle[sd]?|implement(?:ed|s)?|defined|located|happens?|works?|logic|does|when|show me|find)\b", re.I)


def _subject(question: str) -> str:
    """The question without its frame: "which file handles cookies" is about cookies, not files."""
    subject = SCAFFOLDING.sub(" ", question)
    return subject if tokenize(subject) else question


def retrieve_agentic_evidence(db: Session, repository_id: int, question: str, top_k: int = 8) -> dict[str, object]:
    top_k = max(1, min(top_k, 25))
    plan = plan_query(question)
    results = [item for item in search_repository_history(db, repository_id, _subject(question), plan.max_candidates, boosts=plan.boosts, about_code=plan.about_code) if item.relevance_score >= MIN_RELEVANCE]
    if results:
        # Far weaker than the best match means a stray common word, not an answer.
        floor = results[0].relevance_score * 0.3
        results = [item for index, item in enumerate(results) if index == 0 or item.relevance_score >= floor and not set(item.matched_terms) <= GENERIC]
    if RetrievalStrategy.RECENT in plan.strategies and len(results) < top_k:
        # A question about recent change can be answered by date even when no words match.
        seen = {(item.source_type, item.source_id) for item in results}
        results += [item for item in _recent(db, repository_id, top_k) if (item.source_type, item.source_id) not in seen]
    evidence = results[:top_k]
    return {
        "plan": {"intent": plan.intent, "strategies": [item.value for item in plan.strategies], "reason_codes": list(plan.reason_codes)},
        "evidence": [asdict(item) | {"score": item.relevance_score, "retrievers": list(item.retrievers), "matched_terms": list(item.matched_terms)} for item in evidence],
        "critic": evidence_critic(db, repository_id, evidence),
    }


def _recent(db: Session, repository_id: int, limit: int) -> list[SearchResult]:
    def row(kind: str, item, number: int | None, title: str, body: str | None) -> SearchResult:  # noqa: ANN001
        return SearchResult(repository_id, kind, item.id, number, title, snippet(body or title, title), item.html_url, MIN_RELEVANCE, retrievers=("RECENT",))

    releases = db.query(Release).filter_by(repository_id=repository_id).order_by(Release.published_at.desc().nullslast()).limit(2)
    prs = db.query(PullRequest).filter_by(repository_id=repository_id).order_by(PullRequest.updated_at.desc().nullslast()).limit(limit)
    issues = db.query(Issue).filter_by(repository_id=repository_id).order_by(Issue.updated_at.desc().nullslast()).limit(limit)
    rows = [row("RELEASE", item, None, item.name or item.tag, item.body) for item in releases]
    rows += [row("PULL_REQUEST", item, item.github_pr_number, item.title, item.body) for item in prs]
    return rows + [row("ISSUE", item, item.github_issue_number, item.title, item.body) for item in issues]


def evidence_critic(db: Session, repository_id: int, candidates: list[SearchResult]) -> dict[str, object]:
    """Check that every item belongs to this repository and still exists in the synced data."""
    foreign = [item for item in candidates if item.repository_id != repository_id]
    missing = [item for item in candidates if not verify_evidence_source(db, repository_id, item.source_type, item.source_id)]
    source_mix = Counter(item.source_type for item in candidates)
    best = max((item.relevance_score for item in candidates), default=0.0)
    coverage = "NONE" if not candidates else "HIGH" if best >= 0.6 and len(candidates) >= 3 else "MEDIUM" if best >= 0.3 else "LOW"
    return {
        "status": "FAILED" if foreign or missing else "PASSED",
        "repository_isolation_violations": len(foreign),
        "unverifiable_sources": len(missing),
        "grounding_coverage": coverage,
        "best_score": round(best, 4),
        "source_mix": dict(source_mix),
    }


def describe_rag_pipeline() -> dict[str, object]:
    return {
        "status": "ACTIVE_DETERMINISTIC",
        "stages": [
            {"name": "intent_router", "implementation": "Rule-based routing of the question to an answer workflow", "status": "active"},
            {"name": "query_planner", "implementation": "Chooses which evidence types to favour from the wording of the question", "status": "active"},
            {"name": "hybrid_retrieval", "implementation": "BM25 plus TF-IDF cosine over issues, pull requests, releases, documentation and source passages", "status": "active"},
            {"name": "score_fusion", "implementation": "Reciprocal rank fusion scaled by how much of the question is covered", "status": "active"},
            {"name": "neural_embeddings", "implementation": "Not used. No embedding model or cross-encoder runs in this version", "status": "not_implemented"},
            {"name": "grounding_validator", "implementation": "Repository isolation and source-existence checks on every evidence item", "status": "active"},
        ],
        "privacy": "Retrieval is limited to one repository inside the database query.",
    }


def evaluate_retrieval(retrieved_ids: list[str], relevant_ids: set[str], k: int = 5) -> dict[str, float]:
    top = retrieved_ids[:k]
    hits = [1 if item in relevant_ids else 0 for item in top]
    recall = sum(hits) / len(relevant_ids) if relevant_ids else 0.0
    precision = sum(hits) / k if k else 0.0
    reciprocal_rank = next((1 / (idx + 1) for idx, item in enumerate(top) if item in relevant_ids), 0.0)
    dcg = sum(hit / log2(idx + 2) for idx, hit in enumerate(hits))
    idcg = sum(1 / log2(idx + 2) for idx in range(min(len(relevant_ids), k)))
    return {"recall_at_k": round(recall, 4), "precision_at_k": round(precision, 4), "mrr": round(reciprocal_rank, 4), "ndcg": round(dcg / idcg if idcg else 0.0, 4)}
