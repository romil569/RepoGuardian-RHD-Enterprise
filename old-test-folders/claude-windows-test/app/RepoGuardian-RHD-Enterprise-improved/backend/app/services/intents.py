"""Maps a question to the workflow that answers it."""

from __future__ import annotations

import re

from app.services.text import tokenize

RHD_INTENTS = {
    "FULL_REPOSITORY_REVIEW", "REPOSITORY_OVERVIEW", "ARCHITECTURE", "HEALTH_EXPLANATION", "TOP_PRIORITIES", "ISSUE_LOOKUP", "PR_LOOKUP", "DUPLICATE_ANALYSIS",
    "SECURITY_REVIEW", "RELEASE_ANALYSIS", "PR_ANALYSIS", "NEEDS_INFORMATION", "MAINTENANCE", "REPOSITORY_SEARCH", "MAINTAINER_BRIEF", "ACTION_RECOMMENDATION", "UNKNOWN",
}

REFUSAL = re.compile(r"\b(?:invent|fabricate|make up)\b|\bignore\b.{0,20}\bevidence\b")
PR_NUMBER = re.compile(r"\b(?:pr|pull request)\s*#?\s*(\d+)\b")
ISSUE_NUMBER = re.compile(r"\bissue\s*#?\s*(\d+)\b|#(\d+)\b")

# Order matters: the first match wins, so narrow questions come before broad ones.
RULES: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (intent, re.compile(pattern))
    for intent, pattern in (
        ("FULL_REPOSITORY_REVIEW", r"\b(?:full|complete) (?:review|analysis|report)|\breview (?:this |the |my )?repo|\brepository review|executive assessment"),
        ("ARCHITECTURE", r"\barchitectur|\bdiagram\b|\bmodule (?:graph|map)|how (?:do|does|are) (?:the |its )?(?:\w+ )?(?:components|modules|parts|packages|layers) (?:interact|fit|connect|depend|relate|structured|organi[sz]ed|work together)|\bcircular (?:import|depend)"),
        ("REPOSITORY_OVERVIEW", r"what (?:does|is) (?:this|the) (?:repo|repository|project|codebase|app)\b|\bproject do\b|explain (?:this|the) (?:repo|repository|project|codebase)|\boverview\b|\bbig picture\b|\bhigh[- ]level (?:view|summary)|tech(?:nology)? stack|technologies|where (?:do|should) i (?:start|begin)|important (?:directories|folders|files)|get(?:ting)? started"),
        ("DUPLICATE_ANALYSIS", r"\bduplicat|\bsimilar (?:issues|reports)|\bsame (?:bug|problem|issue|thing)\b|\bissue clusters?\b"),
        ("NEEDS_INFORMATION", r"\bneeds?[- ]info|\bmissing information|\bincomplete\b|\bmore information\b|\bneed more (?:info|detail)"),
        ("SECURITY_REVIEW", r"\bsecurity\b|\bvulnerab|\bsecrets?\b.{0,20}\b(?:leak|expos|issue)|\bcredential"),
        ("RELEASE_ANALYSIS", r"\breleas(?:e|es|ed|ing)\b|\bregress|\bafter v?\d+\.\d|\b(?:safe|ready|can we|should we) (?:to )?(?:ship|deploy|go live)|\bv?\d+\.\d+(?:\.\d+)?\b.{0,20}\b(?:break|broke|cause)|\b(?:break|broke|broken|cause)\w*\b.{0,30}\bv?\d+\.\d+|\bchangelog"),
        ("MAINTENANCE", r"\btech(?:nical)? debt|\bmaintenance\b|\boutdated\b|\bunmaintained|\bstale\b|\bhotspots?\b|\bdependenc(?:y|ies)\b|\brisky code\b|\bdocumentation gaps?"),
        ("MAINTAINER_BRIEF", r"\bbrief(?:ing)?\b|\bthis week\b|\bweekly\b|\bwhat changed (?:recently|lately)|\bcatch me up\b|\brecent (?:activity|changes)\b|\bwhat(?:'s| is) new\b"),
        ("HEALTH_EXPLANATION", r"\bhealth(?:y)?\b|\bscore\b"),
        ("TOP_PRIORITIES", r"\bfix first\b|\bpriorit|\bwork on (?:next|first|today)|\bmost (?:important|urgent|critical)|\btop risks?\b|\bwhat should i (?:do|fix)"),
        ("ACTION_RECOMMENDATION", r"\breview queue\b|\bapprovals?\b|\bpending actions?\b"),
        ("PR_ANALYSIS", r"\bpull requests?\b|\bprs?\b"),
    )
)


# Used only when no rule matches. Words that suggest a workflow, strongest first: 2 is enough alone, 1 needs company.
_VOCABULARY: dict[str, dict[int, str]] = {
    "REPOSITORY_OVERVIEW": {2: "purpose framework stack folder tour onboarding newcomer beginner introduce introduction", 1: "software project codebase repo repository about explain summary describe language tool built written made technology software for"},
    "ARCHITECTURE": {2: "cycle cyclic wired structure structured layout layer coupling coupled graph topology", 1: "component module service connect connected together depend import relate communicate talk organized split"},
    "TOP_PRIORITIES": {2: "urgent urgently attention tackle focus critical pressing", 1: "first next now today important biggest worst best fix work problem need matter soon todo start"},
    "SECURITY_REVIEW": {2: "hack hacked hacker attack attacker exploit unsafe insecure cve breach injection leak leaked exposed", 1: "safe risk secret token password permission private"},
    "RELEASE_ANALYSIS": {2: "ship shipping deploy publish launch rollout rollback blocker milestone", 1: "version block blocking blocked ready safe new production upgrade"},
    "DUPLICATE_ANALYSIS": {2: "repeated twice overlapping overlap identical alike", 1: "same similar issue ticket report bug already"},
    "NEEDS_INFORMATION": {2: "unclear vague clarify clarification unanswered", 1: "missing lack lacking without detail reproduce step information reporter ask issue ticket"},
    "MAINTENANCE": {2: "refactor refactoring cleanup debt legacy churn messy abandoned neglected todo deprecated fragile", 1: "old change often frequently dependency file library package improve untested test documentation"},
    "MAINTAINER_BRIEF": {2: "digest recap progress standup yesterday lately recently", 1: "last seven day week month happen happened activity update summary summarize new did past since changed"},
    "PR_ANALYSIS": {2: "mergeable unmerged", 1: "merge merged review reviewed change open waiting contribution contributor"},
    "HEALTH_EXPLANATION": {2: "wellbeing", 1: "state condition shape good bad maintained active overall project repo"},
}
VOCABULARY = {intent: {term: weight for weight, words in levels.items() for term in tokenize(words)} for intent, levels in _VOCABULARY.items()}
# "Where is X" and "how does X work" ask about the code itself.
CODE_QUESTION = re.compile(r"^\s*(?:where (?:is|are|do|does)|how (?:does|is|are)|which (?:file|function|class|module|setting))\b")


def _by_vocabulary(text: str) -> str | None:
    if CODE_QUESTION.search(text):
        return None
    terms = set(tokenize(text))
    scores = {intent: sum(weight for term, weight in words.items() if term in terms) for intent, words in VOCABULARY.items()}
    best = max(scores.values())
    leaders = [intent for intent, score in scores.items() if score == best]
    return leaders[0] if best >= 2 and len(leaders) == 1 else None


def referenced_numbers(question: str) -> tuple[int | None, int | None]:
    """The (pull request, issue) numbers named in a question."""
    text = question.lower()
    pr = PR_NUMBER.search(text)
    issue = ISSUE_NUMBER.search(PR_NUMBER.sub(" ", text))
    return (int(pr.group(1)) if pr else None, int(issue.group(1) or issue.group(2)) if issue else None)


def route_intent(question: str) -> str:
    text = question.lower().strip()
    if not text:
        return "FULL_REPOSITORY_REVIEW"
    if REFUSAL.search(text):
        return "UNKNOWN"
    pr, issue = referenced_numbers(text)
    if pr:
        return "PR_LOOKUP"
    if issue:
        return "ISSUE_LOOKUP"
    for intent, pattern in RULES:
        if pattern.search(text):
            return intent
    if not re.search(r"[a-z0-9]{2,}", text):
        return "UNKNOWN"
    return _by_vocabulary(text) or "REPOSITORY_SEARCH"
