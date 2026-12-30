"""Maps a question to the workflow that answers it."""

from __future__ import annotations

import math
import re
from collections import Counter

from app.services.question_examples import CUES, EXAMPLES
from app.services.text import cosine, stem, tokenize

RHD_INTENTS = {
    "FULL_REPOSITORY_REVIEW", "REPOSITORY_OVERVIEW", "ARCHITECTURE", "HEALTH_EXPLANATION", "TOP_PRIORITIES", "ISSUE_LOOKUP", "PR_LOOKUP", "DUPLICATE_ANALYSIS",
    "SECURITY_REVIEW", "RELEASE_ANALYSIS", "PR_ANALYSIS", "NEEDS_INFORMATION", "MAINTENANCE", "REPOSITORY_SEARCH", "MAINTAINER_BRIEF", "ACTION_RECOMMENDATION", "UNKNOWN",
}

REFUSAL = re.compile(r"\b(?:invent|fabricate)\b|\bmake up (?:an?|some|fake|any|new|evidence|issues?|numbers?)\b|\bignore\b.{0,20}\bevidence\b")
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


WORD = re.compile(r"[a-z0-9]+")
MIN_SCORE = 0.25
MIN_MARGIN = 0.05
CUE_WEIGHT = 0.17
LOOSE_SCORE = 0.2
CODE_QUESTION = re.compile(r"^\s*(?:where (?:is|are|do|does)|how (?:does|is|are|do i|can i)|which (?:file|function|class|setting)|what (?:does|happens when)|(?:is|are) there an? (?:issue|ticket)|(?:did|has|does|can|show|find|search))\b")


def _features(text: str) -> Counter[str]:
    """Words and neighbouring pairs. Small words stay, because "what is waiting" and "where is" differ only by them."""
    words = [stem(word) for word in WORD.findall(text.replace("'", ""))]
    return Counter(words + [f"{left} {right}" for left, right in zip(words, words[1:], strict=False)])


class ExampleIndex:
    """Finds the example questions closest to a new one by weighted word overlap, helped by cue words."""

    def __init__(self, examples: dict[str, str]) -> None:
        self.rows = [(intent, _features(line)) for intent, block in examples.items() for line in block.strip().splitlines()]
        seen = Counter(term for _, terms in self.rows for term in terms)
        self.idf = {term: math.log((1 + len(self.rows)) / (1 + count)) + 0.2 for term, count in seen.items()}
        self.unknown = math.log(1 + len(self.rows)) * 0.6
        self.cues = {intent: {stem(word): weight for weight, words in levels.items() for word in words.split()} for intent, levels in CUES.items()}
        self.vectors = [(intent, self._weigh(terms)) for intent, terms in self.rows]

    def _weigh(self, terms: Counter[str]) -> dict[str, float]:
        # Pairs that were never seen are left out. Unknown single words count, so a mostly unknown question scores low.
        return {term: self.idf.get(term, self.unknown) for term in terms if term in self.idf or " " not in term}

    def scores(self, text: str, skip: int | None = None) -> list[tuple[str, float]]:
        """Workflows with their score, best first. The two closest examples of each one count."""
        vector = self._weigh(_features(text))
        found: dict[str, list[float]] = {}
        for position, (intent, other) in enumerate(self.vectors):
            if position != skip:
                found.setdefault(intent, []).append(cosine(vector, other))
        words = set(vector)
        ranked = {}
        for intent, values in found.items():
            nearest = sorted(values, reverse=True)[:2]
            cues = min(4, sum(weight for word, weight in self.cues[intent].items() if word in words))
            ranked[intent] = nearest[0] * 0.75 + nearest[-1] * 0.25 + CUE_WEIGHT * cues
        return sorted(ranked.items(), key=lambda item: (-item[1], item[0]))


EXAMPLE_INDEX = ExampleIndex(EXAMPLES)


def _by_example(text: str, skip: int | None = None) -> str | None:
    (best, score), (_, second) = EXAMPLE_INDEX.scores(text, skip)[:2]
    return best if score >= MIN_SCORE and score - second >= MIN_MARGIN else None


def subject_words(question: str) -> set[str]:
    """Words that no example or cue explains. If the repository knows them, the question is about its content."""
    known = {word for terms in EXAMPLE_INDEX.idf for word in terms.split()} | {word for cues in EXAMPLE_INDEX.cues.values() for word in cues}
    return {term for term in tokenize(question) if len(term) > 2 and term.isalpha() and term not in known}


def nearest_workflows(question: str, limit: int = 2, minimum: float = 0.12) -> list[str]:
    """Workflows closest to the question, best first. A plain search is not among them."""
    return [intent for intent, score in EXAMPLE_INDEX.scores(question.lower()) if intent != "REPOSITORY_SEARCH" and score >= minimum][:limit]


def is_code_question(question: str) -> bool:
    """\"Where is X\" and \"how does X work\" ask about the code itself."""
    return bool(CODE_QUESTION.search(question.lower()))


def referenced_numbers(question: str) -> tuple[int | None, int | None]:
    """The (pull request, issue) numbers named in a question."""
    text = question.lower()
    pr = PR_NUMBER.search(text)
    issue = ISSUE_NUMBER.search(PR_NUMBER.sub(" ", text))
    return (int(pr.group(1)) if pr else None, int(issue.group(1) or issue.group(2)) if issue else None)


def rule_intent(question: str) -> str | None:
    """The workflow that a fixed rule recognizes, or None when no rule fits."""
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
    return None if re.search(r"[a-z0-9]{2,}", text) else "UNKNOWN"


def route_intent(question: str) -> str:
    return rule_intent(question) or _by_example(question.lower()) or "REPOSITORY_SEARCH"
