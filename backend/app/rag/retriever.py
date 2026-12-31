from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.models import IndexedDocument
from app.services.text import Corpus, cosine, snippet, tokenize, vectorize

RRF_K = 60
DOC_FILE = re.compile(r"(?:^|/)docs?/|\.(?:md|rst|adoc|txt)$", re.I)
CHANGELOG = re.compile(r"(?:^|/)(?:changelog|changes|history|news|release[-_]?notes)[^/]*$", re.I)
TEST_FILE = re.compile(r"(?:^|/)(?:tests?|__tests__|spec|fixtures)/|(?:^|/)test_[^/]*$|[._](?:test|spec)\.\w+$", re.I)


@dataclass(frozen=True)
class SearchResult:
    repository_id: int
    source_type: str
    source_id: int
    github_number: int | None
    title: str
    snippet: str
    source_url: str | None
    relevance_score: float
    file_path: str | None = None
    start_line: int | None = None
    end_line: int | None = None
    matched_terms: tuple[str, ...] = field(default_factory=tuple)
    retrievers: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class ScoredDocument:
    document_id: int
    bm25: float
    tfidf: float
    fused: float
    coverage: float
    matched_terms: tuple[str, ...]
    retrievers: tuple[str, ...]


def _path_weight(path: str | None, terms: list[str]) -> float:
    """For a question about how the code works: the code itself, before tests and old release notes."""
    if not path:
        return 1.0
    if CHANGELOG.search(path):
        return 0.4
    if TEST_FILE.search(path):
        return 0.6
    named = set(tokenize(re.sub(r"[/_.\-]", " ", path))) & set(terms)
    weight = 0.7 if DOC_FILE.search(path) else 1.0
    # Of two files with the same name, the one nearer to the top is usually the implementation.
    return weight * (1.5 if named else 1.0) / (1 + 0.2 * path.count("/"))


def _file_weights(rows: Sequence[Any], terms: list[str], corpus: Corpus, weights: dict[int, float]) -> dict[int, float]:
    """A file that comes back to the subject again and again handles it. One that mentions it in passing does not."""
    mentions: dict[str, float] = defaultdict(float)
    for row in rows:
        if row.file_path and not CHANGELOG.search(row.file_path) and not TEST_FILE.search(row.file_path):
            mentions[row.file_path] += sum((row.token_vector or {}).get(term, 0.0) * corpus.idf(term) for term in terms)
    most = max(mentions.values(), default=0.0)
    if not most:
        return weights
    return {row.id: weights[row.id] * (1 + mentions.get(row.file_path or "", 0.0) / most) for row in rows}


def rank_documents(db: Session, repository_id: int, query: str, source_types: set[str] | None = None, boosts: dict[str, float] | None = None, about_code: bool = False) -> list[ScoredDocument]:
    """Score one repository's documents with BM25 and TF-IDF cosine, then fuse the two rankings.

    The repository filter is part of the SQL query, so documents from other
    repositories are never loaded, let alone scored.
    """
    terms = list(dict.fromkeys(tokenize(query)))
    if not terms:
        return []
    # Column rows only: the full text of every document is not needed for scoring.
    rows = db.query(IndexedDocument.id, IndexedDocument.source_type, IndexedDocument.title, IndexedDocument.token_vector, IndexedDocument.file_path).filter(IndexedDocument.repository_id == repository_id)
    if source_types:
        rows = rows.filter(func.lower(IndexedDocument.source_type).in_(source_types))
    rows = rows.all()
    documents = [(row.id, row.source_type.lower(), row.token_vector or vectorize(row.title)) for row in rows]
    weights = {row.id: _path_weight(row.file_path, terms) for row in rows} if about_code else {}
    corpus = Corpus(vector for _, _, vector in documents)
    if about_code:
        weights = _file_weights(rows, terms, corpus, weights)
    query_weights = corpus.weigh(vectorize(query))
    total_idf = sum(corpus.idf(term) for term in terms) or 1.0
    scored = []
    for document_id, source_type, vector in documents:
        matched = tuple(term for term in terms if term in vector)
        if not matched:
            continue
        coverage = sum(corpus.idf(term) for term in matched) / total_idf
        scored.append((document_id, source_type, corpus.bm25(terms, vector), cosine(query_weights, corpus.weigh(vector)), coverage, matched))
    by_bm25 = {row[0]: rank for rank, row in enumerate(sorted(scored, key=lambda row: (-row[2], row[0])), start=1)}
    by_tfidf = {row[0]: rank for rank, row in enumerate(sorted(scored, key=lambda row: (-row[3], row[0])), start=1)}
    results = []
    for document_id, source_type, bm25, tfidf, coverage, matched in scored:
        fused = (1 / (RRF_K + by_bm25[document_id]) + 1 / (RRF_K + by_tfidf[document_id])) * (RRF_K + 1) / 2
        # Rank fusion alone hides weak matches; scaling by query coverage exposes them.
        fused *= (0.35 + 0.65 * coverage) * (boosts or {}).get(source_type, 1.0) * weights.get(document_id, 1.0)
        results.append(ScoredDocument(document_id, bm25, tfidf, fused, coverage, matched, ("BM25", "TFIDF")))
    return sorted(results, key=lambda item: (-item.fused, item.document_id))


def _quotable(doc: IndexedDocument) -> str:
    """The text as it is in the file. The last line of an indexed passage only lists its symbols."""
    text = doc.text or doc.title
    return text.rsplit("\n", 1)[0] if doc.start_line and "\n" in text else text


def search_repository_history(db: Session, repository_id: int, query: str, top_k: int = 5, source_types: set[str] | None = None, boosts: dict[str, float] | None = None, about_code: bool = False) -> list[SearchResult]:
    ranked = rank_documents(db, repository_id, query, source_types, boosts, about_code)[: top_k * 3]
    documents = {doc.id: doc for doc in db.query(IndexedDocument).filter(IndexedDocument.id.in_([item.document_id for item in ranked]), IndexedDocument.repository_id == repository_id)}
    results: list[SearchResult] = []
    per_file: dict[str, int] = {}
    for item in ranked:
        doc = documents.get(item.document_id)
        if not doc:
            continue
        if doc.file_path:
            # At most two passages per file, so one long file cannot fill the evidence list.
            per_file[doc.file_path] = per_file.get(doc.file_path, 0) + 1
            if per_file[doc.file_path] > 2:
                continue
        results.append(
            SearchResult(
                repository_id=doc.repository_id,
                source_type=doc.source_type.upper(),
                source_id=doc.source_id,
                github_number=doc.github_number,
                title=doc.title,
                snippet=snippet(_quotable(doc), query),
                source_url=doc.source_url,
                relevance_score=round(min(item.fused, 1.0), 4),
                file_path=doc.file_path,
                start_line=doc.start_line,
                end_line=doc.end_line,
                matched_terms=item.matched_terms,
                retrievers=item.retrievers,
            )
        )
        if len(results) >= top_k:
            break
    return results
