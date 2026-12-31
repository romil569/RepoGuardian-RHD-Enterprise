from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Iterable

TOKEN_RE = re.compile(r"[a-zA-Z0-9_+#.-]+")
CAMEL_RE = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")

STOPWORDS = frozenset(
    "a an and any are as at be been but by can could did do does for from had has have how i if in into is it its just me my no not of on or our out over please "
    "should so some than that the their them then there these they this those to too us was we were what when where which who why will with would you your about after "
    "all also am because before being both during each few he her here him his more most she such up very while".split()
)


def stem(token: str) -> str:
    """Conservative English stemmer: folds plurals and -ing/-ed so 'uploads' meets 'upload'."""
    if len(token) <= 3 or not token.isalpha():
        return token
    if token.endswith("ies") and len(token) > 4:
        return token[:-3] + "y"
    if token.endswith(("sses", "shes", "ches", "xes")):
        return token[:-2]
    if token.endswith("s") and not token.endswith(("ss", "us", "is")):
        token = token[:-1]
    for suffix in ("ing", "ed"):
        if token.endswith(suffix) and len(token) - len(suffix) >= 4:
            base = token[: -len(suffix)]
            if len(base) > 4 and base[-1] == base[-2] and base[-1] not in "ls":
                base = base[:-1]
            return base
    return token


def tokenize(text: str | None) -> list[str]:
    """Lower-cased search terms. Identifiers are kept whole and also split into words."""
    if not text:
        return []
    terms: list[str] = []
    for raw in TOKEN_RE.findall(text):
        raw = raw.strip(".-+")
        if len(raw) < 2:
            continue
        whole = raw.lower()
        if whole not in STOPWORDS:
            terms.append(stem(whole))
        if re.fullmatch(r"v?\d+(\.\d+)+\S*", whole):
            continue
        parts = [part.lower() for chunk in re.split(r"[_.\-#+]", raw) for part in CAMEL_RE.split(chunk)]
        if len(parts) > 1:
            terms.extend(stem(part) for part in parts if len(part) > 1 and part not in STOPWORDS)
    return terms


def vectorize(text: str | None) -> dict[str, float]:
    """Raw term counts. Weighting happens at query time, when corpus statistics are known."""
    return {token: float(count) for token, count in Counter(tokenize(text)).items()}


def cosine(left: dict[str, float], right: dict[str, float]) -> float:
    if not left or not right:
        return 0.0
    if len(left) > len(right):
        left, right = right, left
    dot = sum(value * right[token] for token, value in left.items() if token in right)
    if not dot:
        return 0.0
    return dot / (math.sqrt(sum(value * value for value in left.values())) * math.sqrt(sum(value * value for value in right.values())))


class Corpus:
    """BM25 and TF-IDF scoring over the documents of ONE repository."""

    def __init__(self, vectors: Iterable[dict[str, float]]) -> None:
        self.frequency: Counter[str] = Counter()
        self.size = 0
        total_length = 0.0
        for vector in vectors:
            self.size += 1
            total_length += sum(vector.values())
            self.frequency.update(vector.keys())
        self.average_length = total_length / self.size if self.size else 1.0

    def idf(self, token: str) -> float:
        seen = self.frequency.get(token, 0)
        return math.log(1 + (self.size - seen + 0.5) / (seen + 0.5))

    def bm25(self, query: Iterable[str], vector: dict[str, float], k1: float = 1.2, b: float = 0.75) -> float:
        length = sum(vector.values()) or 1.0
        score = 0.0
        for token in query:
            count = vector.get(token)
            if count:
                score += self.idf(token) * count * (k1 + 1) / (count + k1 * (1 - b + b * length / self.average_length))
        return score

    def weigh(self, vector: dict[str, float]) -> dict[str, float]:
        return {token: (1 + math.log(max(count, 1.0))) * self.idf(token) for token, count in vector.items()}


def snippet(text: str, query: str, length: int = 240) -> str:
    """The most query-dense window of the text, cut on word boundaries."""
    flat = re.sub(r"\s+", " ", text).strip()
    if len(flat) <= length:
        return flat
    lowered = flat.lower()
    words = [word for word in dict.fromkeys(tokenize(query)) if len(word) > 2]
    positions = [match.start() for word in words[:12] for match in list(re.finditer(re.escape(word), lowered))[:20]]
    start = 0
    if positions:
        start = max(positions, key=lambda pos: sum(1 for other in positions if pos <= other < pos + length))
        start = max(0, start - 40)
        if start:
            start = flat.find(" ", start) + 1
    clipped = flat[start : start + length]
    if start + length < len(flat):
        clipped = clipped.rsplit(" ", 1)[0] + "…"
    return ("…" if start else "") + clipped
