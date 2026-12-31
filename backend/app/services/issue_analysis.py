"""Deterministic analysis of single issues.

Every `confidence` here is the strength of the rule that fired, on a fixed scale.
It is not a measured probability; docs/evaluation.md has the measured numbers.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache

from sqlalchemy.orm import Session

from app.agents.tools.analysis import classify_issue
from app.core.config import settings
from app.db.models import Issue, PullRequest, Release
from app.services.security_intelligence import HIDDEN_SECRET, redact_untrusted_text
from app.services.text import cosine, tokenize

SYNONYMS = {
    **dict.fromkeys(["login", "logon", "signin", "sign-in", "authenticate", "authentication", "password", "credential"], "auth"),
    **dict.fromkeys(["crash", "break", "broken", "broke", "error", "exception", "traceback", "failure", "reject", "stopp", "stop"], "fail"),
    **dict.fromkeys(["freeze", "frozen", "hang", "lag", "latency", "performance", "slowness"], "slow"),
    **dict.fromkeys(["docs", "doc", "readme"], "documentation"),
    **dict.fromkeys(["picture", "photo", "png", "jpeg", "jpg"], "image"),
    **dict.fromkeys(["attach", "attachment", "attachments"], "upload"),
    **dict.fromkeys(["startup", "boot", "launch"], "start"),
}
# Words that say little about WHICH problem is described.
GENERIC = frozenset(
    "fail issue bug problem work use user add support update upgrade latest release new version app application system please fix get make see try run expect expected actual step reproduce "
    "environment window linux macos python node item change valid still newest require need want provide describe message".split()
)

SECURITY_RULES: tuple[tuple[str, float, re.Pattern[str]], ...] = tuple(
    (code, weight, re.compile(pattern, re.I))
    for code, weight, pattern in (
        ("KNOWN_CVE", 0.5, r"\bCVE-\d{4}-\d{4,}\b|\bGHSA(?:-[a-z0-9]{4}){3}\b"),
        ("CREDENTIAL_EXPOSURE", 0.45, r"\b(?:api[ _-]?key|token|secret|password|credential|private key)s?\b.{0,40}\b(?:leak\w*|expos\w*|appears?|logged|in (?:the )?logs?|plain ?text|visible|printed)\b|\b(?:leak\w*|expos\w*)\b.{0,40}\b(?:api[ _-]?key|token|secret|password|credential)s?\b"),
        ("AUTHENTICATION_BYPASS", 0.45, r"\bauth(?:entication|orization)?[ -]bypass|\bbypass(?:es|ing)? (?:the )?(?:auth|login|permission)|\bprivilege escalation|\bwithout (?:being )?(?:authenticated|logged in|permission)"),
        ("INJECTION_REPORT", 0.45, r"\b(?:sql|command|code|shell|template|header|ldap) injection|(?<![-\w])xss(?![-\w])|\bcross[- ]site (?:script|request)\w*|(?<![-\w])csrf(?![-\w]|\s+(?:tokens?|cookies?|headers?|middleware|protection|checks?|values?|fields?)\b)|\bssrf\b|\bpath traversal|\bdirectory traversal (?:attack|vulnerab|exploit|flaw|bug|issue)"),
        ("RCE_INDICATOR", 0.5, r"\bremote code execution|\bRCE\b|\barbitrary code"),
        ("DEPENDENCY_VULNERABILITY", 0.4, r"\bvulnerab\w+ (?:dependenc|package|version|in )|\b(?:dependenc\w+|package) .{0,20}vulnerab"),
        ("DESCRIBED_ATTACK", 0.35, r"\battackers?\b.{0,30}\b(?:can|could|may|to|keeps?|gains?|reads?)\b|\battacker-(?:influenced|controlled|supplied)|\bman[- ]in[- ]the[- ]middle|\bMITM\b|\ballows? (?:an |any )?(?:attacker|anonymous|unauthenticated)|\bexploit(?:s|ed|able)?\b"),
        ("KNOWN_ADVISORY", 0.5, r"\bPYSEC-\d{4}-\d+|\bCWE-\d+|\bRUSTSEC-\d{4}-\d+"),
        ("GENERAL_SECURITY_WORDING", 0.35, r"\bvulnerabilit\w*|\bsecurity (?:issue|flaw|hole|risk|bug|problem)|\bsensitive (?:data|information)"),
    )
)
NEGATION = re.compile(r"\b(?:no|not|without|never|isn't|not a|no real)\b[^.!?\n]{0,40}$", re.I)

# Wording that ties a problem to an update. A bare number is not enough: "in 0.60 seconds" and "TLS 1.3" are no releases.
RELEASE_WORDING = re.compile(
    r"\bafter\b[^.!?\n]{0,25}\b(?:update|updating|updated|upgrade|upgrading|upgraded|release)\b(?!\s+(?:to|of|on|in)\s+(?:the|our|my|their|an?)\s+(?!latest|new|newer|newest|last|current|version|release))"
    r"|\bsince\s+(?:(?:the|an?|my|our|i|we|last|latest|recent|newest)\s+){0,3}(?:update|updating|updated|upgrade|upgrading|upgraded|release(?!\s+of))\b"
    r"|\b(?:when|by|from|following|on)\s+(?:(?:i|we|an|the)\s+)?(?:updating|upgrading|upgrade)\b"
    r"|\b(?:started|began|broken?|fails?|failing)\s+(?:right\s+)?after\b(?!\s+(?:an?|the)\s+(?:upgrade|update)\s+(?:to|of|on)\b)"
    r"|\b(?:after|since)\s+(?:the\s+)?(?:version\s+|v)\d+\.\d+"
    r"|\b(?:stopped working|(?:an?|this|possible|performance)\s+regression(?!\s+(?:tests?|coverage|suite))|regression(?:\s+(?:since|from|introduced|after)|\s*:)|regressed|used to work|no longer works?)\b",
    re.I,
)
VERSION_CONTEXT = re.compile(r"(?:(?:(?<=\s)>|\b(?:newer|later|higher) than|\babove)\s*(?:version\s+)?|\b(?:after|since|from|in|starting with|introduced in|broke(?:n)? (?:in|by)|as of)\s+(?:(?:the|version|release|upgrading to|updating to|requests|package)\s+){0,3})v?(\d+\.\d+(?:\.\d+)?)\b(?!\s+(?:to|through|up to)\s+v?\d)(?!\s*(?:s|ms|sec|seconds?|minutes?|%|x|mb|gb|kb)\b)", re.I)
FENCED = re.compile(r"```.*?(?:```|\Z)|~~~.*?(?:~~~|\Z)", re.S)
PRIORITY_LABEL = re.compile(r"\b(?:p0|p1|critical|blocker|urgent|high[- ]?priority|priority[:/ -]*(?:high|critical))\b", re.I)

REQUIREMENTS: dict[str, dict[str, str]] = {
    "BUG": {
        "steps to reproduce": r"steps?\s*(?:to reproduce)?\s*:|to reproduce|reproduc(?:e|tion|er)|minimal example|```|^\s*1[.)]\s",
        "expected behavior": r"\bexpect(?:ed|s)?\b|\bshould\b|\bsupposed to\b|\beven though\b|\bdocumented as\b|\bideally\b|\brather than\b|\binstead of\b|\bcorrect(?:ly)? (?:would|behaviou?r)\b|\bneeds? to\b|\bopposite of\b|\bused to\b|\bworked (?:fine |well )?(?:in|before|until|on)\b",
        "actual behavior": r"\bactual(?:ly)?\b|\binstead\b|\bbut (?:it|the|i)\b|\bcurrently\b|\bgot\b|\breturns?\b|\bshows?\b|\bsays?\b|\bdisplays?\b|\breject\w*|\braises?\b|\bthrows?\b|\bcrash(?:es|ed)\b|\bfreezes?\b|\bhangs?\b|\bfails? (?:with|to|when)\b",
        "environment": r"\benvironment\b|\bwindows\b|\bmac ?os\b|\blinux\b|\bubuntu\b|\bchrome\b|\bfirefox\b|\bsafari\b|\bedge\b|\bandroid\b|\bios\b|\bdocker\b|\bpython \d|\bnode \d",
        "application/library version": r"\bversion\b|\bv?\d+\.\d+(?:\.\d+)?\b",
        "error message/logs": r"\b\w*error\b|\b\w*exception\b|\btraceback\b|\btimed out\b|\b\w+Warning\b|\bstack ?trace\b|\blogs?\b|\bcode \d{3}\b",
    },
    "PERFORMANCE": {
        "workload/input size": r"\b\d+\s*(?:mb|gb|kb|k|rows|items|files|requests|users)\b|\blarge\b|\bworkload\b",
        "expected performance": r"\bexpect(?:ed)?\b|\bused to take\b|\bshould take\b|\bcompared (?:to|with)\b",
        "actual performance": r"\bactual\b|\bfreez|\bslow|\btakes?\b|\bseconds?\b",
        "environment": r"\benvironment\b|\bwindows\b|\bmac ?os\b|\blinux\b|\bchrome\b|\bedge\b|\bpython\b|\bnode\b",
        "version": r"\bversion\b|\bv?\d+\.\d+(?:\.\d+)?\b",
        "timings": r"\b\d+(?:\.\d+)?\s*(?:s|sec|seconds?|ms|minutes?|x)\b",
    },
    "SECURITY_RELATED": {
        "affected area": r"\bapi\b|\blogs?\b|\bauth|\bendpoint\b|\bfile\b|\bmodule\b|\bdependenc|\bpackage\b",
        "impact": r"\bimpact\b|\bexpos|\bsensitive\b|\bleak|\battacker\b|\ballows?\b|\bsecurity\b",
    },
    "DOCUMENTATION": {"location": r"\breadme\b|\bsection\b|\bpage\b|\binstallation\b|\bdocs?\b|https?://", "proposed correction": r"\btypo\b|\bshould\b|\breplace\b|\binstead\b|\bmissing\b|\boutdated\b"},
    "FEATURE_REQUEST": {
        "use case": r"\buse case\b|\bso (?:that|i|we|users)\b|\busers?\b|\bwhen\b|\bbecause\b|\bfor example\b|\bneed\b",
        "expected benefit": r"\bbenefit\b|\ballow|\bhelp|\beasier\b|\bfaster\b|\bsupport\b|\bimprove",
        "current limitation": r"\bcurrent(?:ly)?\b|\blimitation\b|\bcan(?:not|'t)\b|\bno way\b|\bnot (?:possible|supported)\b|\btoday\b",
    },
}


# Something a maintainer can act on without asking back: code, a link, a picture, a quoted message, a file or numbered steps.
ACTIONABLE = re.compile(r"`[^`\n]{3,}`|```|https?://|<img|!\[|[\"“][^\"”\n]{8,}[\"”]|\b[\w/]+\.(?:py|js|ts|tsx|go|rs|java|rb|php|c|cpp|cs|yml|yaml|json|toml)\b|^\s*\d+[.)]\s", re.M)
WAITING_LABEL = re.compile(r"needs?[- ](?:more[- ])?info|awaiting[- ]response|awaiting[- ](?:more[- ])?info|more info(?:rmation)?|waiting[- ]for[- ](?:user|reporter|response)|needs?[- ]repro", re.I)
# Characters of prose after which a bug report counts as described.
DESCRIBED = 200
# Below this score two issues are worth comparing, but too different to count as reports of one problem.
SAME_PROBLEM = 0.6


def issue_text(issue: Issue) -> str:
    return f"{issue.title}\n{issue.body or ''}\n{' '.join(issue.labels or [])}"


def as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def concept_vector(issue: Issue) -> dict[str, float]:
    """Title-weighted term weights with synonyms folded and generic words damped."""
    weights: dict[str, float] = {}
    for text, weight in ((issue.title or "", 3.0), ((issue.body or "")[:6000], 1.0)):
        for token in tokenize(text):
            if re.fullmatch(r"v?[\d.]+\S*", token):
                continue
            concept = SYNONYMS.get(token, token)
            weights[concept] = weights.get(concept, 0.0) + weight
    return {term: (1 + math.log(value)) * (0.3 if term in GENERIC else 1.0) for term, value in weights.items() if value >= 1}


def distinctive_terms(vector: dict[str, float], common: frozenset[str] = GENERIC) -> set[str]:
    return {term for term in vector if term not in common and len(term) > 2}


def common_terms(vectors: Iterable[dict[str, float]]) -> frozenset[str]:
    """Words that say little in this repository. "session" is telling in most projects, but not in an HTTP library."""
    vectors = list(vectors)
    if len(vectors) < 50:
        return GENERIC  # too few issues to tell a common word from a recurring bug
    counts = Counter(term for vector in vectors for term in vector)
    return GENERIC | {term for term, number in counts.items() if number / len(vectors) >= 0.08}


def without_common(vector: dict[str, float], common: frozenset[str]) -> dict[str, float]:
    return {term: value * 0.3 if term in common and term not in GENERIC else value for term, value in vector.items()}


# What goes wrong, as opposed to where. Two reports about the same area with different symptoms are rarely the same bug.
SYMPTOMS = {
    "HANG": re.compile(r"\bfreez\w*|\bfroze\w*|\bhangs?\b|\bhung\b|\bstops? responding|\bunresponsive|\bslow\w*|\btim(?:e|es|ed|ing)[ -]?out|\btimeouts?\b|TimeoutError", re.I),
    "REJECT": re.compile(r"\breject\w*|\bunsupported\b|\bnot (?:supported|allowed|accepted)\b|\brefus\w*|\binvalid\b", re.I),
    "CRASH": re.compile(r"\bcrash\w*|\bsegfault|\btraceback\b|\b5\d\d\b|\bblank (?:screen|page)|\binternal server error", re.I),
}
EXPECTATION = re.compile(r"\bexpected\b[^:\n]{0,20}:.*?(?=\bactual|\n\s*\n|$)", re.I | re.S)


def symptoms(issue: Issue) -> frozenset[str]:
    return _symptoms(issue.title, (issue.body or "")[:6000])


# Cached because every issue is compared with many others: a repository with 1,300 issues asks about 150,000 times.
@lru_cache(maxsize=8192)
def _symptoms(title: str, body: str) -> frozenset[str]:
    text = f"{title}\n{EXPECTATION.sub(' ', body)}"
    return frozenset(name for name, pattern in SYMPTOMS.items() if pattern.search(text))


def duplicate_state(score: float) -> str:
    if score >= settings.duplicate_very_likely_threshold:
        return "VERY_LIKELY_DUPLICATE"
    return "POSSIBLE_DUPLICATE" if score >= settings.duplicate_possible_threshold else "UNLIKELY_DUPLICATE"


def title_concepts(issue: Issue) -> frozenset[str]:
    return _title_concepts(issue.title)


@lru_cache(maxsize=8192)
def _title_concepts(title: str) -> frozenset[str]:
    return frozenset(SYNONYMS.get(token, token) for token in tokenize(title) if not re.fullmatch(r"v?[\d.]+\S*", token))


@dataclass(frozen=True)
class Comparable:
    """What a comparison needs of one issue, worked out once instead of once for each pair."""

    issue: Issue
    category: str
    vector: dict[str, float]
    length: float
    terms: frozenset[str]
    title: frozenset[str]
    symptoms: frozenset[str]


def comparable(issue: Issue, vector: dict[str, float], category: str, common: frozenset[str] = GENERIC) -> Comparable:
    return Comparable(issue, category, vector, math.sqrt(sum(value * value for value in vector.values())), frozenset(distinctive_terms(vector, common)), title_concepts(issue), symptoms(issue))


def similarity(left: Comparable, right: Comparable, common: frozenset[str] = GENERIC) -> tuple[float, float, float]:
    """The duplicate score, and the wording and title overlap behind it. The same in both directions."""
    first, second = (left.vector, right.vector) if len(left.vector) <= len(right.vector) else (right.vector, left.vector)
    dot = sum([first[term] * second[term] for term in first.keys() & second.keys()])
    semantic = dot / (left.length * right.length) if dot else 0.0
    in_titles = left.title & right.title
    both = len(left.title) + len(right.title) - len(in_titles)
    title = len(in_titles) / both if both else 0.0
    shared, shared_title = left.terms & right.terms, in_titles - common
    same_category = left.category == right.category
    score = 0.6 * semantic + 0.3 * title + (0.1 if same_category else -0.05) + min(len(shared), 5) * 0.02
    if shared_title and same_category:
        score += 0.08
    if not shared:
        score = min(score, 0.25)
    same_symptom = bool(left.symptoms & right.symptoms)
    if same_symptom and shared_title and same_category:
        score += 0.1
    different_symptoms = bool(left.symptoms and right.symptoms and not same_symptom)
    # One word in common between the titles needs a clearly similar description behind it.
    # Same vocabulary but different subject lines is usually "same area", not "same bug".
    if different_symptoms or not shared_title or (len(shared_title) == 1 and semantic < 0.5):
        score = min(score, settings.duplicate_possible_threshold - 0.01)
    return max(0.0, min(score, 1.0)), semantic, title


def explain_duplicate(left: Comparable, right: Comparable, found: tuple[float, float, float], common: frozenset[str] = GENERIC) -> dict[str, object]:
    score, semantic, title = found
    shared, shared_title = left.terms & right.terms, (left.title & right.title) - common
    why = []
    if shared_title:
        why.append("titles share: " + ", ".join(sorted(shared_title)[:4]))
    if shared - shared_title:
        why.append("both mention: " + ", ".join(sorted(shared - shared_title)[:4]))
    if left.symptoms & right.symptoms:
        why.append("same symptom")
    if left.category == right.category:
        why.append(f"same category ({left.category.lower().replace('_', ' ')})")
    return {
        "candidate_issue_id": right.issue.id,
        "github_issue_number": right.issue.github_issue_number,
        "title": right.issue.title,
        "url": right.issue.html_url,
        "state": right.issue.state,
        "semantic_similarity": round(semantic, 4),
        "keyword_overlap": round(title, 4),
        "category_match": left.category == right.category,
        "final_duplicate_score": round(score, 4),
        "duplicate_state": duplicate_state(score),
        "why_similar": "; ".join(why) if shared else "Only weak, generic wording in common.",
    }


def score_duplicate(left: Issue, right: Issue, left_vector: dict[str, float], right_vector: dict[str, float], left_category: str, right_category: str, common: frozenset[str] = GENERIC) -> dict[str, object]:
    one, two = comparable(left, left_vector, left_category, common), comparable(right, right_vector, right_category, common)
    return explain_duplicate(one, two, similarity(one, two, common), common)


def duplicate_result(candidates: list[dict[str, object]], limit: int) -> dict[str, object]:
    ranked = sorted(candidates, key=lambda item: (-float(item["final_duplicate_score"]), int(item["github_issue_number"])))[:limit]
    return {
        "duplicate_candidates": ranked,
        "top_score": ranked[0]["final_duplicate_score"] if ranked else 0.0,
        "duplicate_state": ranked[0]["duplicate_state"] if ranked else "UNLIKELY_DUPLICATE",
    }


def analyze_duplicates(db: Session, issue: Issue, limit: int = 5) -> dict[str, object]:
    rows = db.query(Issue).filter(Issue.repository_id == issue.repository_id).all()
    vectors = {row.id: concept_vector(row) for row in rows}
    common = common_terms(vectors.values())
    vectors = {key: without_common(vector, common) for key, vector in vectors.items()}
    category = str(classify_issue(issue)["category"])
    return duplicate_result([score_duplicate(issue, other, vectors[issue.id], vectors[other.id], category, str(classify_issue(other)["category"]), common) for other in rows if other.id != issue.id], limit)


def analyze_completeness(issue: Issue, category: str) -> dict[str, object]:
    text = f"{issue.title}\n{issue.body or ''}"
    requirements = REQUIREMENTS.get(category)
    if requirements is None:
        length = len((issue.body or "").strip())
        requirements_met = {"description": length >= 40}
    else:
        requirements_met = {name: bool(re.search(pattern, text, re.I | re.M)) for name, pattern in requirements.items()}
        if category == "BUG" and len(prose(issue)) >= DESCRIBED:
            # Somebody who writes a paragraph about a bug describes what happens, whatever words they use.
            requirements_met["actual behavior"] = True
    available = [name for name, met in requirements_met.items() if met]
    missing = [name for name, met in requirements_met.items() if not met]
    score = int(100 * len(available) / len(requirements_met))
    if category in {"DOCUMENTATION", "FEATURE_REQUEST"}:
        score = max(score, 60)  # these are actionable without a full template
    asked = next((label for label in issue.labels or [] if WAITING_LABEL.search(label)), None)
    if asked:
        score = min(score, 30)  # a maintainer already asked
    elif ACTIONABLE.search(issue.body or "") or len(prose(issue)) >= 3 * DESCRIBED:
        score = max(score, 40)  # short, but it points at something concrete
    questions = [f"Please provide {item}." for item in missing]
    return {
        "completeness_score": score,
        "score": score,
        "available_information": available,
        "missing_information": missing,
        "waiting_label": asked,
        "recommended_follow_up_questions": questions,
        "recommended_follow_up": " ".join(questions),
        "issue_type_specific_requirements": list(requirements_met),
        "confidence": 0.7,
    }


def analyze_security(issue: Issue) -> dict[str, object]:
    text = f"{issue.title}\n{issue.body or ''}"
    written = prose(issue)
    signals: dict[str, float] = {}
    quotes: list[str] = []
    for code, weight, pattern in SECURITY_RULES:
        # Headers and variable names in pasted code say nothing about a security problem. A CVE number does, wherever it is.
        searched = text if code == "KNOWN_CVE" else written
        for match in pattern.finditer(searched):
            if NEGATION.search(searched[max(0, match.start() - 60) : match.start()]):
                continue  # "no secret exposure" is not a security report
            if code == "CREDENTIAL_EXPOSURE" and re.search(r"\bnot\b|n't\b|\bhidden\b|\bmasked\b", match.group(0), re.I):
                continue  # "the token is not shown" describes the opposite of a leak
            signals[code] = weight
            quotes.append(re.sub(r"\s+", " ", match.group(0)).strip()[:80])
            break
    if re.search(r"\bsecurity\b", issue.title, re.I) and not NEGATION.search(issue.title.lower().split("security")[0]):
        signals.setdefault("GENERAL_SECURITY_WORDING", 0.35)
    if HIDDEN_SECRET in str(redact_untrusted_text(text)["redacted_text"]):
        signals["CREDENTIAL_IN_TEXT"] = 0.7
        quotes.append("a value that looks like a credential (hidden)")
    if any(re.search(r"\bsecurity\b|vulnerab", label.replace("-", " ").replace("_", " "), re.I) for label in issue.labels or []):
        signals["SECURITY_REVIEW_LABEL"] = 0.4
    score = round(min(1.0, sum(signals.values()) + 0.05), 2)
    if score >= settings.security_escalation_threshold:
        state, handling = "HIGH_SECURITY_SIGNAL", "Route to a maintainer or security review. Do not ask the reporter to post secrets or exploit details publicly."
    elif score >= 0.4:
        state, handling = "POSSIBLE_SECURITY_SENSITIVE", "Read this privately first, in case it contains sensitive details."
    else:
        state, handling = "LOW_SECURITY_SIGNAL", "No special security handling is indicated by the issue text."
    return {"security_state": state, "confidence": score, "signals": sorted(signals), "matched_text": quotes, "recommended_handling": handling, "limitation": "Based on wording and labels only. This does not confirm a vulnerability."}


def prose(issue: Issue) -> str:
    """What the reporter wrote, without pasted code and logs."""
    return f"{issue.title}\n{FENCED.sub(' ', issue.body or '')}"


def mentions_release(issue: Issue, releases: Iterable[Release] = ()) -> bool:
    known = {release.tag.lower().lstrip("v") for release in releases}
    text = prose(issue)
    if any(match[1] in known for match in VERSION_CONTEXT.finditer(text) if not KNOWN_GOOD.search(text[max(0, match.start() - 40) : match.end()])):
        return True
    # Naming a release that was fine, in a report about a problem, says that a later one is not.
    if any(re.search(rf"\b(?:work(?:s|ed|ing)?|fine|not (?:seen|present|happen\w*|reproducible)|absent|no (?:issue|problem)s?)\b[^.!?\n]{{0,40}}(?<![\d.])v?{re.escape(version)}(?!\d|\.\d)", text, re.I) for version in known if "." in version):
        return True
    return any(not NO_REGRESSION.search(text[max(0, match.start() - 40) : match.start()]) for match in RELEASE_WORDING.finditer(text)) or any("regression" in label.lower() for label in issue.labels or [])


# "Neither is a regression" and "fixing this would cause a regression" do not report one.
NO_REGRESSION = re.compile(r"\b(?:neither|not|no|never|isn't|without|would|could|might|cause|causing|avoid|prevent|risk|as)\b[^.!?\n]{0,30}$", re.I)
KNOWN_GOOD = re.compile(r"(?<!stopped )(?<!not )(?<!longer )\b(?:work(?:s|ed|ing)?|fine|ok(?:ay)?|good|revert\w*|roll\w* back|downgrad\w*|last working|before|until|prior to)\b(?:(?!\b(?:but|after|since|broke|stopped|fails?|then)\b)[^.!?;\n]){0,30}$", re.I)


def named_as_start(text: str, pattern: str) -> bool:
    """True if a version is named at least once other than as the one that still worked."""
    return any(not KNOWN_GOOD.search(text[max(0, match.start() - 60) : match.start()]) for match in re.finditer(pattern, text))


def release_regression(issue: Issue, releases: list[Release], related_prs: list[dict[str, object]] | None = None) -> dict[str, object]:
    """Link an issue to releases it names, or to the release just before it was opened."""
    text = f"{issue.title}\n{issue.body or ''}".lower()
    matching: list[dict[str, object]] = []
    named = temporal = False
    if mentions_release(issue, releases):
        created = as_utc(issue.created_at)
        for release in releases:
            tag = release.tag.lower()
            bare = tag.lstrip("v")
            is_named = named_as_start(text, rf"(?<![\w.]){re.escape(tag)}(?![\w.]*\d)") or (bare[:1].isdigit() and "." in bare and named_as_start(text, rf"(?<![\d.])v?{re.escape(bare)}(?![\d]|\.\d)"))
            published = as_utc(release.published_at)
            is_recent = bool(created and published and timedelta(0) <= created - published <= timedelta(days=21))
            if is_named or (is_recent and not temporal):
                named, temporal = named or is_named, temporal or is_recent
                matching.append({"id": release.id, "tag": release.tag, "title": release.name or release.tag, "url": release.html_url, "basis": "named in the issue" if is_named else "published shortly before the issue was opened"})
        state = "STRONG_TEMPORAL_CORRELATION" if named and temporal else "POSSIBLE_POST_RELEASE_REGRESSION"
    else:
        state = "NO_RELEASE_CORRELATION"
    return {
        "regression_state": state,
        "confidence": {"STRONG_TEMPORAL_CORRELATION": 0.75, "POSSIBLE_POST_RELEASE_REGRESSION": 0.5}.get(state, 0.6),
        "matching_releases": matching[:3],
        "related_pull_requests": related_prs or [],
        "explanation": "The timing or wording points to a release. That is correlation, not proof of causation; compare the release changes before concluding."
        if state != "NO_RELEASE_CORRELATION"
        else "The issue does not mention a release or an upgrade.",
    }


def analyze_release_regression(db: Session, issue: Issue, related_prs: list[dict[str, object]] | None = None) -> dict[str, object]:
    releases = db.query(Release).filter_by(repository_id=issue.repository_id).order_by(Release.published_at.desc().nullslast()).limit(30).all()
    return release_regression(issue, releases, related_prs)


def analyze_related_pull_requests(db: Session, issue: Issue, limit: int = 4) -> list[dict[str, object]]:
    vector = concept_vector(issue)
    terms = distinctive_terms(vector)
    results = []
    for pr in db.query(PullRequest).filter_by(repository_id=issue.repository_id):
        text = f"{pr.title}\n{pr.body or ''}"
        linked = bool(re.search(rf"(?:#|/issues/){issue.github_issue_number}\b", text)) or bool(re.search(rf"(?:#|/pull/){pr.github_pr_number}\b", issue.body or ""))
        weights: dict[str, float] = {}
        for token in tokenize(f"{pr.title} {pr.title} {(pr.body or '')[:4000]} {' '.join(str(item.get('path')) for item in (pr.files or [])[:50])}"):
            concept = SYNONYMS.get(token, token)
            weights[concept] = weights.get(concept, 0.0) + (0.3 if concept in GENERIC else 1.0)
        shared = terms & set(weights)
        score = 1.0 if linked else min(0.95, cosine(vector, weights) + min(len(shared), 4) * 0.04)
        if linked or (len(shared) >= 2 and score >= 0.18):
            results.append(
                {
                    "id": pr.id,
                    "number": pr.github_pr_number,
                    "title": pr.title,
                    "url": pr.html_url,
                    "state": pr.state,
                    "relevance_score": round(score, 4),
                    "linked": linked,
                    "why_relevant": "One of the two refers to the other by number." if linked else "Shared terms: " + ", ".join(sorted(shared)[:5]),
                }
            )
    return sorted(results, key=lambda item: item["relevance_score"], reverse=True)[:limit]


def analyze_priority(issue: Issue, category: str, duplicate_analysis: dict[str, object], completeness: dict[str, object], security: dict[str, object], release: dict[str, object], comment_count: int = 0) -> dict[str, object]:
    contributions: list[tuple[str, float]] = [("BASELINE", 0.2)]
    if category == "DOCUMENTATION":
        contributions.append(("LOW_IMPACT_DOCUMENTATION", -0.08))
    if category in {"BUG", "PERFORMANCE"}:
        contributions.append(("USER_IMPACT", 0.18))
    if security["security_state"] == "HIGH_SECURITY_SIGNAL":
        contributions.append(("SECURITY_RISK", 0.45))
    elif security["security_state"] == "POSSIBLE_SECURITY_SENSITIVE":
        contributions.append(("POSSIBLE_SECURITY_RISK", 0.25))
    closest = max((float(str(item["final_duplicate_score"])) for item in duplicate_analysis.get("duplicate_candidates") or []), default=0.0)  # type: ignore[attr-defined]
    if closest >= SAME_PROBLEM:
        contributions.append(("MULTIPLE_RELATED_REPORTS", 0.12))
    if release["regression_state"] != "NO_RELEASE_CORRELATION":
        contributions.append(("POSSIBLE_RELEASE_REGRESSION", 0.14))
    if any(PRIORITY_LABEL.search(label) for label in issue.labels or []):
        contributions.append(("REPOSITORY_HIGH_PRIORITY_LABEL", 0.28))
    if comment_count >= 5:
        contributions.append(("ACTIVE_DISCUSSION", 0.08))
    if int(completeness["completeness_score"]) < 35:
        contributions.append(("INCOMPLETE_REPORT", -0.08))
    score = max(0.0, min(sum(value for _, value in contributions), 1.0))
    if score >= settings.critical_priority_score_threshold:
        priority = "CRITICAL"
    elif score >= settings.high_priority_score_threshold:
        priority = "HIGH"
    else:
        priority = "MEDIUM" if score >= 0.35 else "LOW"
    signals = [name for name, _ in contributions if name != "BASELINE"]
    return {
        "priority": priority,
        "level": priority,
        "confidence": 0.75 if len(signals) >= 2 else 0.6 if signals else 0.4,
        "priority_score": round(score, 4),
        "signals": signals,
        "contributions": [{"signal": name, "weight": value} for name, value in contributions],
        "explanation": "Priority adds up fixed weights for the signals listed. Urgent wording alone has no effect.",
    }


def advanced_escalation(duplicate: dict[str, object], completeness: dict[str, object], security: dict[str, object], release: dict[str, object], priority: dict[str, object]) -> dict[str, object]:
    def result(decision: str, confidence: float, codes: list[str], action: str) -> dict[str, object]:
        return {"decision": decision, "confidence": confidence, "reason_codes": codes, "recommended_action": action}

    if security["security_state"] == "HIGH_SECURITY_SIGNAL":
        return result("URGENT_REVIEW", 0.8, ["HIGH_SECURITY_SIGNAL"], str(security["recommended_handling"]))
    if int(completeness["completeness_score"]) < 35:
        return result("NEEDS_INFORMATION", 0.75, ["INSUFFICIENT_INFORMATION"], "Ask the reporter for the missing details before spending time on a diagnosis.")
    if duplicate["duplicate_state"] == "VERY_LIKELY_DUPLICATE":
        return result("POSSIBLE_DUPLICATE", 0.75, ["VERY_LIKELY_DUPLICATE"], "Compare this with the closest similar issue before working on it separately.")
    if duplicate["duplicate_state"] == "POSSIBLE_DUPLICATE":
        return result("POSSIBLE_DUPLICATE", 0.6, ["POSSIBLE_DUPLICATE"], "Check the similar reports before triaging this one on its own.")
    if priority["priority"] in {"HIGH", "CRITICAL"} or release["regression_state"] != "NO_RELEASE_CORRELATION":
        return result("MAINTAINER_REVIEW", 0.65, ["HIGH_PRIORITY_OR_REGRESSION"], "Have a maintainer look at this with the linked evidence.")
    return result("NORMAL_QUEUE", 0.6, [], "Keep this in the normal triage queue.")
