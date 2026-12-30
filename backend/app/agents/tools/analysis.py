"""Issue classification rules and small repository lookups used by investigations."""

from __future__ import annotations

import re

from sqlalchemy.orm import Session

from app.db.models import Issue, Release

ALLOWED_CLASSIFICATIONS = {"BUG", "FEATURE_REQUEST", "DOCUMENTATION", "QUESTION", "PERFORMANCE", "SECURITY_RELATED", "MAINTENANCE", "OTHER"}
ALLOWED_PRIORITIES = {"LOW", "MEDIUM", "HIGH", "CRITICAL"}
ALLOWED_ESCALATIONS = {"NORMAL_QUEUE", "NEEDS_INFORMATION", "POSSIBLE_DUPLICATE", "MAINTAINER_REVIEW", "URGENT_REVIEW"}

# A label set by a maintainer is stronger evidence than any wording.
LABEL_RULES: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (category, re.compile(pattern, re.I))
    for category, pattern in (
        ("SECURITY_RELATED", r"\bsecurity\b|vulnerab"),
        ("DOCUMENTATION", r"\bdocs?\b|documentation"),
        ("PERFORMANCE", r"\bperf(?:ormance)?\b"),
        ("MAINTENANCE", r"\bmaintenance\b|\bchore\b|\bdependenc|\brefactor|\btech[- ]debt"),
        ("FEATURE_REQUEST", r"\benhancement\b|\bfeature\b|\bproposal\b"),
        ("BUG", r"\bbug\b|\bregression\b|\bdefect\b|\bcrash\b"),
        ("QUESTION", r"\bquestion\b|\bsupport\b|\bhelp\b"),
    )
)

# (category, title weight, pattern). Body matches count one third of a title match.
TEXT_RULES: tuple[tuple[str, float, re.Pattern[str]], ...] = tuple(
    (category, weight, re.compile(pattern, re.I))
    for category, weight, pattern in (
        ("SECURITY_RELATED", 3.0, r"\bCVE-\d{4}-\d+|\bvulnerabilit|\bcredential (?:exposure|leak)|\b(?:api key|token|secret|password)s? (?:is |are |gets? )?(?:leak|expos|appear|print|logged|visible)|\b(?:xss|csrf|ssrf|rce)\b|\bsql injection|\bremote code execution|\bauth(?:entication|orization)? bypass"),
        ("DOCUMENTATION", 2.5, r"\breadme\b|\btypos?\b|\bdocs?\b|\bdocumentation\b|\bdocstring|\bspelling"),
        ("PERFORMANCE", 2.2, r"\bslow(?:er|ly|ness)?\b|\bperformance\b|\bfreez(?:e|es|ing)\b|\blatency\b|\bmemory (?:leak|usage)|\bhigh cpu|\btakes? (?:too long|forever)"),
        ("MAINTENANCE", 2.0, r"\bbump\b|\bupgrade (?:to|from|dependenc)|\bupdate (?:dependenc|pytest|deps)|\bdependenc(?:y|ies) (?:update|upgrade)|\brefactor|\bclean ?up\b|\bdrop support|\bdeprecat"),
        ("BUG", 2.0, r"\bbugs?\b|\bfail(?:s|ed|ing|ure)?\b|\bcrash|\bnot working|\bdoes(?:n't| not) work|\bstopp?ed working|\bbroken?\b|\berrors?\b|\bexception\b|\btraceback\b|\bincorrect|\bwrong\b|\bregression\b|\bunexpected|\btim(?:es?|ed|ing)[ -]?out\b|\b(?:returns?|answers?|responds? with|status|code|http)\s+(?:an? )?5\d\d\b"),
        ("FEATURE_REQUEST", 2.0, r"^\s*\[?(?:idea|proposal|rfc)\b|^\s*(?:add|allow|support|implement|provide|introduce)\b|\bfeature request|\bwould (?:be (?:nice|great|useful|helpful)|like)|\bplease add\b|\bit would help|\benhancement\b|\buse case\b"),
        ("QUESTION", 1.6, r"^\s*(?:how|why|what|where|can|is|does|should)\b.*\?|\?\s*$|\bhow (?:do|can|to)\b"),
    )
)


def classify_issue(issue: Issue) -> dict[str, object]:
    for category, pattern in LABEL_RULES:
        label = next((item for item in issue.labels or [] if pattern.search(item.replace("_", " "))), None)
        if label:
            return {"category": category, "confidence": 0.9, "basis": "label", "explanation": f"The repository label '{label}' maps to this category."}
    title, body = issue.title or "", issue.body or ""
    scores: dict[str, float] = {}
    matched: dict[str, str] = {}
    for category, weight, pattern in TEXT_RULES:
        in_title, in_body = pattern.search(title), pattern.search(body)
        score = (weight if in_title else 0.0) + (weight / 3 if in_body else 0.0)
        if score:
            scores[category] = score
            matched[category] = (in_title or in_body).group(0).strip()
    if not scores:
        return {"category": "OTHER", "confidence": 0.3, "basis": "none", "explanation": "No category wording or label was found."}
    if "BUG" in scores and scores.get("PERFORMANCE", 0.0) < 1:
        scores.pop("PERFORMANCE", None)  # one word such as "latency" in the text of an error report
    ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    category, best = ranked[0]
    margin = best - (ranked[1][1] if len(ranked) > 1 else 0.0)
    confidence = 0.75 if best >= 2 and margin >= 0.8 else 0.6 if best >= 1.5 else 0.45
    return {"category": category, "confidence": confidence, "basis": "wording", "explanation": f"The text contains '{matched[category]}'."}


def get_recent_releases(db: Session, repository_id: int, limit: int = 3) -> list[Release]:
    return db.query(Release).filter_by(repository_id=repository_id).order_by(Release.published_at.desc().nullslast()).limit(limit).all()
