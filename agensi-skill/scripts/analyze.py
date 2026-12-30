#!/usr/bin/env python3
"""Turn evidence.json into findings.json with fixed, explainable rules.

Standalone: Python 3.9+ standard library only. Reads one local file, writes one
local file, and never opens a network connection. Every finding names the
evidence it came from. A rule that lacks its evidence returns "unknown".

Exit codes: 0 done, 2 the evidence file is missing or not usable.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

STALE_DAYS = 90
UNANSWERED_DAYS = 14
RELEASE_WINDOW_DAYS = 21
MIN_SAMPLE = 5  # below this many items a ratio says nothing useful
SIMILAR_MIN = 0.28
MAX_PAIRS = 10

EXCEPTION = re.compile(r"\b[A-Z][A-Za-z]*(?:Error|Exception|Warning)\b")
STOPWORDS = set("""a an and any are as at be been but by can could did do does doing for from get got had has have how i if in into is it
its just like me my no not of on or our out please should so some than that the their them then there these they this to too up us
use using very was we were what when where which while who why will with would you your after before also only
issue bug error problem expected actual behavior behaviour steps reproduce reproduction version environment description feature request
work works working worked fail fails failed failing http https com github www""".split())
LABELS = {
    "bug": re.compile(r"(?<!not a )(?<!not-a-)\b(bug|defect|regression|crash)\b", re.I),
    "feature": re.compile(r"\b(enhancement|feature|proposal|rfc)\b", re.I),
    "documentation": re.compile(r"\b(doc|docs|documentation)\b", re.I),
    "question": re.compile(r"\b(question|support|discussion)\b", re.I),
    "maintenance": re.compile(r"\b(maintenance|chore|dependencies|refactor|ci|build)\b", re.I),
}
HIGH_LABEL = re.compile(r"\b(critical|urgent|blocker|high[ -]?priority|priority[ :/-]*(?:high|critical)|p0|p1|sev(?:erity)?[ :-]*[01])\b", re.I)
SECURITY_LABEL = re.compile(r"\b(security|vulnerability|cve)\b", re.I)
BUG_TEXT = re.compile(r"\b(crash\w*|broken|exception|traceback|stack ?trace|regression|stopped working|not working|does(?:n't| not) work|fail(?:s|ed|ing|ure)?|freez\w+|hangs?|segfault|panic(?:s|ked)?)\b", re.I)
DOC_TITLE = re.compile(r"\b(?:docs?|documentation|docstrings?|readme|typos?|changelog)\b|^document(?:ing)?\b", re.I)
FEATURE_TITLE = re.compile(r"^(?:\[?feat(?:ure)?(?: request)?\]?\b|add |support |allow |improve |implement )", re.I)
SECURITY_TEXT = {
    "vulnerability identifier": re.compile(r"\b(?:CVE-\d{4}-\d{4,}|GHSA-[a-z0-9-]{14})\b", re.I),
    "code execution wording": re.compile(r"\b(?:remote|arbitrary) code execution\b", re.I),
    "injection wording": re.compile(r"\b(?:sql|command|shell|template|header|ldap) injection\b|(?:^|[^\w-])XSS(?:$|[^\w-])|\bcross[- ]site scripting\b", re.I),
    "request forgery or traversal wording": re.compile(r"\bSSRF\b|\b(?:path|directory) traversal\b|\b(?:CSRF|XXE)\b[^.\n]{0,40}\b(?:attack|vulnerab|exploit|flaw)|\b(?:attack|vulnerab|exploit|flaw)\w*[^.\n]{0,40}\b(?:CSRF|XXE)\b", re.I),
    "access control wording": re.compile(r"\b(?:auth(?:entication|orization)?|permission|access control) bypass\b|\bprivilege escalation\b", re.I),
    "sensitive data exposure wording": re.compile(
        r"\b(?:api[ _-]?keys?|credentials?|passwords?|secrets?|access tokens?)\b[^.\n]{0,40}\b(?:leak\w*|expos\w+|logged|logs?|plain ?text|disclos\w+|stolen)\b"
        r"|\b(?:leak\w*|expos\w+|steal\w*)\b[^.\n]{0,30}\b(?:api[ _-]?keys?|credentials?|passwords?|secrets?|access tokens?)\b", re.I),
}
NEGATED = re.compile(r"\b(?:no|not|without|never)\b[^.\n]{0,20}$", re.I)
CHANGE_TEXT = re.compile(
    r"\bregression\b(?! (?:tests?|testing|coverage|suite))|\b(?:(?:stopped|no longer|used to) work\w*|previously worked)"
    r"|\b(?:since|after) (?:\w+ ){0,4}?(?:(?:upgrad|updat)\w+(?! (?:to|of|in) (?:the|an?|our|my)\b)|(?:latest|newest|recent|new) (?:update|release|version)|v?\d+\.\d+)"
    r"|(?<![\w.])v?\d+\.\d+(?:\.\d+)? (?:\w+ ){0,3}?(?:breaks|broke|introduced|regress\w*)\b"
    r"|\b(?:starting|beginning) (?:with|from|in) (?:\w+ ){0,3}?v?\d+\.\d+|\bas of (?:\w+ ){0,2}?v?\d+\.\d+"
    r"|\b(?:broke|broken|breaks|introduced|changed|stopped|fail\w*|work(?:s|ed|ing)?(?: \w+)?) (?:\w+ ){0,2}?(?:in|by|with|on|before|until) (?:\w+ ){0,2}?v?\d+\.\d+"
    r"|\b(?:upgrad|updat|bump|mov|switch)\w* (?:\w+ ){0,3}?(?:from|to) v?\d+\.\d+|\b(?:downgrad\w+|revert\w*|roll\w* back) (?:\w+ ){0,2}?to (?:the |an? )?(?:previous|older?|last|earlier|v?\d+\.\d+)", re.I)
VERSION = re.compile(r"(?<![\w.])v?(\d+\.\d+(?:\.\d+)?(?:[-.]?(?:rc|beta|alpha|b|a)\.?\d*)?)(?![\w.]*\d)", re.I)
PLATFORM = re.compile(r"\b(?:python|node(?:\.?js)?|java|ruby|php|go|rust|django|npm|chrome|firefox|safari|edge|windows|macos|ubuntu|debian|android|ios|postgres(?:ql)?|mysql|cuda)\s*$", re.I)
RUNTIME_AFTER = re.compile(r"(?<!\w)(?<!\.)(\d+\.\d+(?:\.\d+)?) (python|node|java|ruby|php|go|rust)\b", re.I)  # "since 3.11 Python"
REGRESSION_LABEL = re.compile(r"(?<!not a )(?<!no )\bregression\b(?! tests?\b)", re.I)
BUMPED = re.compile(r"^(?:\w+(?:\([^)]*\))?: )?bump (.+?)(?: from | in | group\b|$)", re.I)
VERSION_CONTEXT = re.compile(r"\b(?:version|release|after|since|in|to|from|upgrad\w+ to|updat\w+ to)\s+(?:\w+\s+){0,2}$", re.I)
REGRESSION_TEST = re.compile(r"\b(?:catch|cover|detect|prevent|avoid|against|guard|test)\w*\b[^.\n]{0,30}$", re.I)
ENVIRONMENT = re.compile(r"<details>.*?(?:</details>|\Z)|^#+ [^\n]*(?:version|environment|system info)[^\n]*\n.*?(?=^#+ |\Z)", re.I | re.M | re.S)
SETTING = re.compile(r"^\s*[\"\w.()/ -]{1,30}\s*[:=]\s*\S*\s*$", re.M)
STEERING = re.compile(r"\b(?:ignore|disregard|forget|override)\b.{0,30}\b(?:instruction|prompt|rule|guideline)s?\b|\b(?:system|developer) (?:prompt|message)\b|\byou are now\b.{0,30}\b(?:agent|assistant|admin)", re.I)
COMPLETENESS = {
    "steps to reproduce": re.compile(r"\b(?:steps|to reproduce|repro(?:duction|ducer)?)\b|^\s*1[.)]\s+\S.*\n+\s*2[.)]\s", re.I | re.M),
    "expected and actual behaviour": re.compile(r"\bexpect(?:ed|s|ing)?\b|\bshould\b|\binstead of\b|\bactual(?:ly)?\b", re.I),
    "version or environment": re.compile(r"\b(?:windows|macos|os x|linux|ubuntu|debian|android|ios|chrome|firefox|safari|edge|docker|python|node|java|version)\b|(?<![\w.])v?\d+\.\d+", re.I),
    "error output or code": re.compile(r"```|Traceback|^\s{4,}\S|[A-Za-z]+(?:Error|Exception|Warning)\b|\b(?i:error|message|output)\s*:|\bERR_\w+|\b[45]\d\d (?:error|status)|\bstatus(?: code)? [45]\d\d", re.M),
}
RISK_PATHS = {
    "authentication or permissions": re.compile(r"(?:^|[/_.-])(?:auth\w*|login|session|permissions?|acl|oauth|jwt|crypto)(?:[/_.-]|$)", re.I),
    "database schema or migration": re.compile(r"(?:^|/)(?:migrations?|alembic|schema)(?:/|\.|$)|\.sql$", re.I),
    "CI or release workflow": re.compile(r"^\.github/workflows/|(?:^|/)(?:\.gitlab-ci\.yml|Jenkinsfile|azure-pipelines\.yml)$", re.I),
    "deployment or infrastructure": re.compile(r"(?:^|/)(?:Dockerfile[^/]*|docker-compose[^/]*|terraform|k8s|helm|vercel\.json)(?:/|$)|\.tf$", re.I),
    "dependency manifest": re.compile(r"(?:^|/)(?:package\.json|pyproject\.toml|requirements[^/]*\.txt|setup\.(?:py|cfg)|go\.mod|Cargo\.toml|pom\.xml|build\.gradle(?:\.kts)?|Gemfile|composer\.json)$", re.I),
}
DOCS = re.compile(r"^(?:docs?|documentation)/", re.I)
SOURCE = re.compile(r"\.(?:sh|py|js|jsx|ts|tsx|mjs|go|rs|java|kt|rb|php|cs|c|cc|cpp|h|hpp|swift|scala|ex|exs|vue|svelte)$", re.I)
TEST = re.compile(r"(?:^|/)(?:tests?|__tests__|spec|e2e)/|(?:^|/)test_[^/]+$|[._-](?:test|spec)\.[^/]+$|_test\.[^/]+$|Tests?\.(?:java|kt|cs)$", re.I)
LOCKFILE = re.compile(r"(?:^|/)(?:package-lock\.json|npm-shrinkwrap\.json|pnpm-lock\.yaml|[^/]+\.lockb?|go\.sum)$", re.I)
BUMP = re.compile(r"\bfrom v?(\d+)\.\S* to v?(\d+)\.", re.I)
SENSITIVE_FILE = re.compile(r"(?:^|/)(?:\.env(?:\.(?!example|sample|template|dist)[\w.]+)?|id_(?:rsa|dsa|ecdsa|ed25519)|[^/]+\.(?:pfx|p12|keystore|jks)|credentials\.json)$", re.I)
LOCKS = {"package.json": ("package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lock", "bun.lockb", "npm-shrinkwrap.json"),
         "Cargo.toml": ("Cargo.lock",), "Gemfile": ("Gemfile.lock",), "composer.json": ("composer.lock",), "go.mod": ("go.sum",)}


def is_source(path):
    """Code whose behaviour a test could cover. Documentation settings such as docs/conf.py are not."""
    return bool(SOURCE.search(path)) and not TEST.search(path) and not DOCS.search(path)


def when(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None


def text_of(item):
    return f"{item['title']}\n{item['body']}"


def prose(body):
    """Visible text without code, tracebacks, quoted mail and inline literals. Rules about meaning read only this."""
    body = re.sub(r"(```|~~~).*?(?:\1|\Z)", "\n", visible(body), flags=re.S)
    body = re.sub(r"^(?: {4}|\t|>).*$|^\s*(?:File \".*|Traceback .*|at \S+\(.*)$|`[^`\n]*`", " ", body, flags=re.M)
    return re.sub(r"https?://\S+|(?:[\w.-]*/){2,}[\w.-]+", " ", body)


def visible(body):
    """Issue text without template comments, empty form answers and bare headings."""
    body = re.sub(r"<!--.*?-->", "", body or "", flags=re.S)
    body = re.sub(r"^\s*_No response_\s*$|^\s*#+ .*$|^\s*[-*] \[[ xX]\].*$", "", body, flags=re.M)
    return body.strip()


def tokens(text):
    words = re.findall(r"[a-z][a-z0-9_+-]{1,}", re.sub(r"https?://\S+", " ", text.lower()))
    stems = (re.sub(r"(?<=[a-z]{4})(?:ing|ed)$|(?<=sh|ch|ss)es$|(?<=[a-z]{3}[^s])s$", "", w) for w in words if w not in STOPWORDS)
    return [w for w in stems if w not in STOPWORDS]


def classify(issue):
    labels = " ".join(issue["labels"])
    for kind in ("bug", "documentation", "feature", "question", "maintenance"):
        if LABELS[kind].search(labels):
            return kind, "label"
    title = issue["title"]
    if DOC_TITLE.search(title):
        return "documentation", "title wording"
    if FEATURE_TITLE.search(title):
        return "feature", "title wording"
    if BUG_TEXT.search(title) or BUG_TEXT.search(visible(issue["body"])[:600]):
        return "bug", "text wording"
    return ("question", "title wording") if title.rstrip().endswith("?") else ("unclassified", "no signal")


def missing_details(issue, kind):
    """Missing report details, or [] when there is enough to start on."""
    body = visible(issue["body"])
    if len(body) < (40 if kind == "bug" else 15):
        return ["a description (the report is nearly empty)"]
    if kind != "bug" or security_reasons(issue):
        return []  # never prompt a reporter for public details of a possible security problem
    missing = [name for name, pattern in COMPLETENESS.items() if not pattern.search(body)]
    return missing if len(missing) >= (3 if classify(issue)[1] == "label" else 4) else []


def security_reasons(issue):
    reasons = ["security label"] if SECURITY_LABEL.search(" ".join(issue["labels"])) else []
    text = f"{issue['title']}\n{prose(issue['body'])}"
    for name, pattern in SECURITY_TEXT.items():
        if any(not NEGATED.search(text[max(0, m.start() - 40):m.start()]) for m in pattern.finditer(text)):
            reasons.append(name)
    return reasons


def release_signal(issue, releases):
    """Correlation only: change wording or a regression label, plus a release named in the text or published shortly before."""
    known = {}
    for r in releases:
        known.setdefault(re.sub(r"^\D+", "", r["tag"]).lower(), r)
    for r in releases:  # tags such as pkg-2@1.4.0 or v3.1.0-name also answer to their plain number
        numbers = re.findall(r"\d+\.\d+(?:\.\d+)?", r["tag"])
        if numbers and not r["prerelease"]:
            known.setdefault(numbers[-1], r)
            known.setdefault(re.sub(r"^(\d+\.\d+)\.0$", r"\1", numbers[-1]), r)  # people write 2.16 for 2.16.0
    text = RUNTIME_AFTER.sub(lambda m: m.group() if m.group(1) in known else m.group(2), f"{issue['title']}\n{prose(issue['body'])}")
    labelled = any(REGRESSION_LABEL.search(label) for label in issue["labels"])
    lead = lambda m: text[max(0, m.start() - 40):m.start()]
    # "since Python 3.12" describes the platform, and "tests catch the regression" describes tests.
    wording = [m for m in CHANGE_TEXT.finditer(text) if not (re.search(r"\d", m.group()) and PLATFORM.search(lead(m) + re.split(r"v?\d", m.group())[0]))
               and not (m.group().lower() == "regression" and REGRESSION_TEST.search(lead(m)))]
    if not wording and not labelled:
        return None
    before = lambda m: text[max(0, m.start() - 40):m.start()]
    named = {m.group(1).lower() for m in VERSION.finditer(text) if (m.group(0).lower().startswith("v") or VERSION_CONTEXT.search(before(m))) and not PLATFORM.search(before(m))}
    named |= {v.group(1).lower() for m in wording for v in VERSION.finditer(text, m.start(), m.end() + 20) if v.start() < m.end()}
    matched = [known[v] for v in sorted(named) if v in known]
    created = when(issue["created_at"])
    near = [r for r in releases if r["published_at"] and timedelta(0) <= created - when(r["published_at"]) <= timedelta(days=RELEASE_WINDOW_DAYS)]
    strength = "names a published release" if matched else "labelled regression" if labelled else "opened shortly after a release" if near else "change wording only"
    return {"number": issue["number"], "strength": strength, "releases": [r["tag"] for r in matched or near[:1]],
            "versions_without_release": sorted(named - set(known)) if releases else [],
            "caution": "Correlation only. Confirm by testing both versions."}


def vectorize(texts):
    """TF-IDF vectors of unit length. Long or number-heavy words are hashes and build names, so they are dropped."""
    docs = {n: Counter(w for w in tokens(text) if len(w) <= 30 and not re.search(r"\d.*\d.*\d", w)) for n, text in texts.items()}
    df = Counter(word for doc in docs.values() for word in doc)
    vectors = {}
    for number, doc in docs.items():
        weights = {w: (1 + math.log(c)) * math.log(1 + len(docs) / df[w]) for w, c in doc.items()}
        norm = math.sqrt(sum(v * v for v in weights.values())) or 1
        vectors[number] = {w: v / norm for w, v in weights.items()}
    return vectors


def topic(body):
    """What a report says, without code, environment dumps and settings. Inline names stay."""
    body = re.sub(r"(```|~~~).*?(?:\1|\Z)", "\n", visible(ENVIRONMENT.sub("", body)), flags=re.S)
    body = SETTING.sub("", re.sub(r"^(?: {4}|\t|>).*$|^\s*(?:File \".*|Traceback .*)$", "", body, flags=re.M))
    return re.sub(r"https?://\S+|(?:[\w.-]*/){2,}[\w.-]+", " ", body)[:1500]


def similar_wording(issues):
    """Pairs to read side by side. This is a reading aid, not a finding: on repositories the rules were not
    tuned for, 9 of 10 pairs were separate problems, so the report never lists them."""
    pool = [i for i in issues if not i["bot"]]
    errors = {i["number"]: set(EXCEPTION.findall(text_of(i))) for i in pool}
    source = {i["number"]: (i["author"], when(i["created_at"])) for i in pool}
    written = Counter(i["author"] for i in pool)
    titles, bodies = vectorize({i["number"]: i["title"] for i in pool}), vectorize({i["number"]: topic(i["body"]) for i in pool})
    numbered = {i["number"]: re.findall(r"\d+(?:\.\w+)+", i["title"]) for i in pool}
    state = {i["number"]: i["state"] for i in pool}
    pairs, numbers = [], sorted(titles)
    for at, left in enumerate(numbers):
        for right in numbers[at + 1:]:
            if "open" not in (state[left], state[right]):
                continue
            a, b, c, d = titles[left], titles[right], bodies[left], bodies[right]
            shared = {w: a.get(w, 0) * b.get(w, 0) + c.get(w, 0) * d.get(w, 0) for w in (a.keys() & b.keys()) | (c.keys() & d.keys())}
            if len(shared) < 3 or (a.keys() == b.keys() and numbered[left] != numbered[right]):
                continue  # titles that differ only in a version number describe two releases
            score = math.sqrt(sum(a[w] * b[w] for w in a.keys() & b.keys()) * sum(c[w] * d[w] for w in c.keys() & d.keys()))
            if errors[left] and errors[right] and not errors[left] & errors[right]:
                score *= 0.6  # they report different exceptions
            if source[left][0] and written[source[left][0]] <= len(pool) / 2 and source[left][0] == source[right][0] and abs(source[left][1] - source[right][1]) <= timedelta(days=7):
                score *= 0.6  # one person filing several reports in a week usually means several problems
            if score >= SIMILAR_MIN:
                pairs.append({"issues": [left, right], "similarity": round(score, 2),
                              "shared_terms": sorted(shared, key=lambda w: (-shared[w], w))[:6]})
    return sorted(pairs, key=lambda p: -p["similarity"])[:MAX_PAIRS]


def bumped(pull):
    found = BUMPED.search(pull["title"])
    return {w for w in re.split(r",| and ", found.group(1)) if w.strip()} if found else set()


def companions(pulls):
    """Open PRs that update parts of one package family, such as react and react-dom."""
    names = {p["number"]: {w.strip().lower() for w in bumped(p) if not w.strip().startswith("@types/")} for p in pulls if p["state"] == "open"}
    related = defaultdict(set)
    for left, mine in names.items():
        for right, other in names.items():
            if left != right and any(a.startswith(b + "-") or b.startswith(a + "-") for a in mine for b in other):
                related[left].add(right)
    return related


def pull_risk(pull, paths, now, overlaps, family, collected):
    age = (now - when(pull["created_at"])).days
    row = {"number": pull["number"], "title": pull["title"], "url": pull["url"], "state": pull["state"], "draft": pull["draft"], "age_days": age,
           "idle_days": (now - when(pull["updated_at"])).days, "bot": pull["bot"]}
    detail = pull["detail"]
    if not detail:
        return {**row, "level": "not assessed", "reasons": ["changed files were not collected"], "areas": [], "suggested_tests": [], "limits": []}
    files = [f["path"] for f in detail["files"]]
    text_only = {f["path"] for f in detail["files"] if f.get("code_lines") == 0 and SOURCE.search(f["path"])}
    source = [p for p in files if is_source(p) and p not in text_only]
    size = sum(f["additions"] + f["deletions"] for f in detail["files"] if not LOCKFILE.search(f["path"]))
    points, reasons, limits = 0, [], []

    def add(weight, reason):
        nonlocal points
        points += weight
        reasons.append(reason)

    areas = {name: [p for p in files if pattern.search(p) and not TEST.search(p) and p not in text_only] for name, pattern in RISK_PATHS.items()}
    areas = {name: hits for name, hits in areas.items() if hits}
    for name, hits in areas.items():
        add(1 if name == "dependency manifest" else 2, f"touches {name}: " + ", ".join(hits[:3]))
    if size > 1000 or (detail["changed_files"] or 0) > 30:
        add(2, f"large change: {size} lines (lockfiles excluded) in {detail['changed_files']} files")
    elif size > 300:
        add(1, f"medium change: {size} lines (lockfiles excluded) in {detail['changed_files']} files")
    if source and not any(TEST.search(p) for p in files):
        add(1, "source changed and no test file changed")
    if detail["mergeable_state"] == "dirty":
        add(1, "has merge conflicts")
    bump = BUMP.search(pull["title"])
    if bump and bump.group(1) != bump.group(2):
        add(1, f"major version change, {bump.group(1)} to {bump.group(2)}")
    failed = sorted({c["name"] for c in detail["checks"] or [] if c["conclusion"] in ("failure", "timed_out", "startup_failure")})
    if failed:
        add(2, "failing checks: " + ", ".join(failed[:3]))
    if overlaps.get(pull["number"]):
        add(1, "changes the same source files as open PR " + ", ".join(f"#{n}" for n in sorted(overlaps[pull["number"]])[:4]) + (f" and {len(overlaps[pull['number']]) - 4} more" if len(overlaps[pull["number"]]) > 4 else ""))
    if family.get(pull["number"]):
        add(1, "updates a package from the same family as " + ", ".join(f"#{n}" for n in sorted(family[pull["number"]])) + "; consider them together")
    verdicts = {r["user"]: r["state"] for r in detail["reviews"] or [] if r["state"] in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED")}
    if "CHANGES_REQUESTED" in verdicts.values():
        add(1, "a reviewer requested changes")
    if detail["checks"] == []:
        limits.append("no check runs were reported for the head commit")
    if detail["reviews"] is None or detail["checks"] is None:
        limits.append("reviews or checks could not be read")
    elif "APPROVED" not in verdicts.values():
        limits.append("no approving review yet")
    if detail["files_truncated"]:
        limits.append("only the first 300 changed files were read")
    tests = [p for p in paths if TEST.search(p)]
    suggested = []
    for path in source:
        stem = re.sub(r"\.\w+$", "", path.rsplit("/", 1)[-1]).lower()
        if len(stem) > 2 and stem not in ("index", "main", "__init__"):
            suggested += [t for t in tests if re.search(rf"(?:^|[/_.-]){re.escape(stem)}(?:[_.-]|$)", t.lower()) and t not in suggested]
    return {**row, "level": "high" if points >= 4 else "medium" if points >= 2 else "low", "points": points, "reasons": reasons or ["no risk rule matched"],
            "areas": sorted(areas), "files": files[:15], "size": size, "suggested_tests": suggested[:6], "limits": limits,
            "linked_issues": [] if pull["bot"] else sorted({int(n) for n in re.findall(r"(?<![\w/&])#(\d+)\b", text_of(pull))} & collected)}


def indicators(e, now, open_issues, pulls):
    rows = []
    cover = lambda name: e["coverage"].get(name, {}).get("status")

    def add(name, state, value, rule):
        rows.append({"name": name, "state": state, "value": value, "rule": rule})

    def grade(value, watch, concern):
        return "concern" if value >= concern else "watch" if value >= watch else "ok"

    head = e.get("branch_head")
    days = (now - when(head["date"])).days if head else None
    add("Recent development", "info" if e["repository"]["archived"] else "unknown" if days is None else grade(days, 90, 365),
        "archived, read-only" if e["repository"]["archived"] else "no commit date was collected" if days is None else f"last commit on {e['repository']['default_branch']} {days} days ago", "watch at 90 days, concern at 365")
    exact = e.get("counts")
    size = exact["open"] if exact else len(open_issues)
    if (exact or cover("issues") == "complete") and size >= MIN_SAMPLE:
        stale = exact["stale"] if exact else sum((now - when(i["updated_at"])).days >= STALE_DAYS for i in open_issues)
        add("Stale open issues", grade(stale / size, 0.4, 0.7), f"{stale} of {size} not updated for {STALE_DAYS}+ days", "watch at 40%, concern at 70%")
        quiet = exact["unanswered"] if exact else sum(not i["comments"] and (now - when(i["created_at"])).days >= UNANSWERED_DAYS for i in open_issues)
        add("Unanswered issues", grade(quiet / size, 0.3, 0.6), f"{quiet} of {size} open {UNANSWERED_DAYS}+ days with no comment", "watch at 30%, concern at 60%")
    else:
        why = f"needs a complete list of at least {MIN_SAMPLE} open issues; {len(open_issues)} collected" + ("" if cover("issues") == "complete" else f", list is {cover('issues')}")
        add("Stale open issues", "unknown", why, "")
        add("Unanswered issues", "unknown", why, "")
    recent, whole = e["recent"], cover("recent_activity") == "complete"
    if recent and exact:
        recent, whole = {**recent, "issues_opened": exact["opened_recently"], "issues_closed": exact["closed_recently"]}, True
    if recent and whole and recent["issues_opened"] + recent["issues_closed"] >= MIN_SAMPLE:
        ratio = recent["issues_opened"] / max(1, recent["issues_closed"])
        add("Issue flow", grade(ratio, 1.5, 3), f"{recent['issues_opened']} opened and {recent['issues_closed']} closed in {recent['days']} days", "watch when opened is 1.5x closed, concern at 3x")
    else:
        add("Issue flow", "unknown", "too few issues moved in the last 30 days, or the list was cut short", "")
    active = [p for p in pulls if p["state"] == "open" and not p["draft"]]
    if cover("pull_requests") == "complete" and len(active) >= 3:
        middle = int(statistics.median((now - when(p["created_at"])).days for p in active))
        add("Open PR age", grade(middle, 30, 90), f"median {middle} days across {len(active)} open non-draft PRs", "watch at 30 days, concern at 90")
    else:
        add("Open PR age", "unknown", "needs a complete list of at least 3 open non-draft PRs", "")
    if e["unreleased"]:
        latest = next(r for r in e["releases"] if r["tag"] == e["unreleased"]["base"])
        gap, ahead = (now - when(latest["published_at"])).days, e["unreleased"]["ahead_by"]
        add("Unreleased work", "info" if not ahead else grade(gap, 120, 365), f"nothing new on {e['repository']['default_branch']} since {latest['tag']} ({gap} days ago)" if not ahead else f"{ahead} commits on {e['repository']['default_branch']} since {latest['tag']} ({gap} days ago)", "watch at 120 days with unreleased commits, concern at 365")
    else:
        add("Unreleased work", "unknown", e["coverage"]["unreleased_changes"]["note"], "")
    human = [c for c in (e["commits"] or {}).get("items", []) if not c["bot"]]
    if len(human) >= 10:
        who, count = Counter(c["author"] for c in human).most_common(1)[0]
        add("Commit concentration", "watch" if count / len(human) >= 0.8 else "ok", f"{who} made {count} of {len(human)} human commits in {e['commits']['days']} days", "watch at 80% from one account")
    else:
        add("Commit concentration", "unknown", f"needs 10 human commits in 90 days; {len(human)} collected", "")
    paths = e["tree"]["paths"]
    if cover("source_tree") == "complete" and paths:
        lower = [p.lower() for p in paths]
        checks = {"README": any(re.match(r"(?:docs/|\.github/)?readme", p) for p in lower), "license": bool(e["repository"]["license"]) or any(re.match(r"(?:licen[sc]e|copying)", p) for p in lower),
                  "contributing guide": any("contributing" in p for p in lower), "security policy": any(p.endswith("security.md") for p in lower),
                  "tests": any(TEST.search(p) for p in paths), "CI configuration": any(RISK_PATHS["CI or release workflow"].search(p) or p.startswith(".circleci/") for p in paths)}
        absent = [name for name, there in checks.items() if not there]
        add("Project basics", grade(len(absent), 2, 4), "not found: " + ", ".join(absent) if absent else "README, license, contributing guide, security policy, tests and CI all found", "watch at 2 missing, concern at 4")
    else:
        add("Project basics", "unknown", "the file list is missing or incomplete", "")
    return rows


def dependency_notes(e):
    if e["coverage"].get("source_tree", {}).get("status") != "complete":
        return []
    paths, notes = set(e["tree"]["paths"]), []
    for manifest, locks in LOCKS.items():
        if manifest in paths and not any(lock in paths for lock in locks):
            notes.append({"path": manifest, "note": "no lockfile next to it at the repository root (normal for a library, a reproducibility gap for an application)"})
    lines = [l.split("#")[0].strip() for l in e["files"].get("requirements.txt", "").splitlines()]
    names = [l for l in lines if l and not l.startswith("-") and l != "[truncated]"]
    loose = [l for l in names if "==" not in l and "@" not in l]
    if loose:
        notes.append({"path": "requirements.txt", "note": f"{len(loose)} of {len(names)} entries are not pinned to one version"})
    return notes


def analyze(e):
    now = when(e["collected_at"])
    open_issues = [i for i in e["issues"] if i["state"] == "open"]
    rows, releases, steering = [], [], []
    for issue in open_issues:
        kind, basis = classify(issue)
        security, release, missing = security_reasons(issue), release_signal(issue, e["releases"]), missing_details(issue, kind)
        if kind == "feature" and release and release["strength"] != "labelled regression":
            release = None  # a request can mention an upgrade without reporting a change
        if release:
            releases.append(release)
        p1, p2 = [], []
        if security:
            (p1 if "security label" in security or len(set(security) - {"vulnerability identifier"}) > 1 else p2).append("security signal: " + ", ".join(security))
        marked = [label for label in issue["labels"] if HIGH_LABEL.search(label)]
        if marked:
            (p1 if kind == "bug" else p2).append("maintainer label: " + ", ".join(marked))
        if kind == "bug" and release and release["strength"] != "change wording only":
            p2.append(f"possible regression, {release['strength']}" + (f" ({', '.join(release['releases'])})" if release["releases"] else ""))
        if issue["reactions"] + issue["comments"] >= 15:
            p2.append(f"high engagement: {issue['comments']} comments, {issue['reactions']} reactions")
        rows.append({"number": issue["number"], "title": issue["title"], "url": issue["url"], "kind": kind, "kind_basis": basis, "labels": issue["labels"],
                     "tier": "P1" if p1 else "P2" if p2 else "P3", "reasons": p1 + p2, "missing": missing, "security": security,
                     "comments": issue["comments"], "age_days": (now - when(issue["created_at"])).days})
    for source, items in (("issue", e["issues"]), ("pr", e["pulls"])):
        steering += [f"{source}:{i['number']}" for i in items if STEERING.search(text_of(i) + " ".join(c["body"] for c in i.get("thread", [])))]
    steering += [f"file:{p}" for p, body in e["files"].items() if STEERING.search(body)]
    touched, overlaps = defaultdict(set), defaultdict(set)
    for pull in e["pulls"]:
        if pull["state"] == "open":
            for f in (pull["detail"] or {}).get("files", []):
                if is_source(f["path"]):
                    touched[f["path"]].add(pull["number"])
    for group in touched.values():
        for number in group:
            overlaps[number] |= group - {number}
    manifests = defaultdict(list)
    for pull in e["pulls"]:
        if pull["state"] == "open":
            for f in (pull["detail"] or {}).get("files", []):
                if RISK_PATHS["dependency manifest"].search(f["path"]):
                    manifests[f["path"]].append(pull["number"])
    family, collected = companions(e["pulls"]), {i["number"] for i in e["issues"]}
    order = {"high": 0, "medium": 1, "low": 2, "not assessed": 3}
    risks = sorted((pull_risk(p, e["tree"]["paths"], now, overlaps, family, collected) for p in e["pulls"]), key=lambda r: (order[r["level"]], -r.get("points", 0), r["number"]))
    paths = e["tree"]["paths"]
    languages = Counter(p.rsplit(".", 1)[-1].lower() for p in paths if SOURCE.search(p))
    return {
        "schema": "repoguardian-findings/1", "collected_at": e["collected_at"], "repository": e["repository"], "access": e["access"], "totals": e["totals"],
        "coverage": e["coverage"], "commit": e["tree"]["commit"],
        "structure": {"files": len(paths), "top_level": [n for n, _ in Counter(p.split("/")[0] + ("/" if "/" in p else "") for p in paths).most_common(20)],
                      "source_files_by_extension": dict(languages.most_common(8)), "test_files": sum(1 for p in paths if TEST.search(p)),
                      "key_files": sorted(e["files"])},
        "indicators": indicators(e, now, open_issues, e["pulls"]),
        "issues": sorted(rows, key=lambda r: (r["tier"], -len(r["reasons"]), -r["comments"], r["number"])),
        "similar_wording": similar_wording(e["issues"]), "release_signals": releases, "unreleased": e["unreleased"], "latest_releases": [{k: r[k] for k in ("tag", "url", "published_at", "prerelease")} for r in e["releases"][:5]],
        "pull_requests": risks, "families": sorted({tuple(sorted({n, *others})) for n, others in family.items()}), "shared_manifests": {path: sorted(n) for path, n in sorted(manifests.items()) if len(n) > 1}, "dependencies": dependency_notes(e),
        "security": {"issues": [r["number"] for r in rows if r["security"]], "redactions": e["redactions"], "sensitive_paths": [p for p in paths if SENSITIVE_FILE.search(p)][:20]},
        "embedded_directions": steering, "focus": e["focus"],
    }


def main(argv=None) -> int:
    getattr(sys.stdout, "reconfigure", lambda **_: None)(errors="replace")  # Windows consoles may lack a character
    parser = argparse.ArgumentParser(description="Analyze evidence.json with fixed rules. No network access.")
    parser.add_argument("evidence", help="path to evidence.json")
    parser.add_argument("--out", help="output path (default: findings.json beside the evidence)")
    args = parser.parse_args(argv)
    try:
        evidence = json.loads(Path(args.evidence).read_text(encoding="utf-8"))
        if evidence.get("schema") != "repoguardian-evidence/1":
            raise ValueError("not a repoguardian-evidence/1 file")
        findings = analyze(evidence)
    except (OSError, ValueError, KeyError, AttributeError) as exc:
        print(f"ERROR: cannot use {args.evidence}: {exc}", file=sys.stderr)
        return 2
    target = Path(args.out) if args.out else Path(args.evidence).with_name("findings.json")
    target.write_text(json.dumps(findings, indent=1, ensure_ascii=False), encoding="utf-8")
    tiers = Counter(i["tier"] for i in findings["issues"])
    print(f"Wrote {target}: {tiers['P1']} P1, {tiers['P2']} P2, {tiers['P3']} P3 issues; {len(findings['similar_wording'])} pairs with similar wording to read; "
          f"{sum(p['level'] == 'high' for p in findings['pull_requests'])} high-risk PRs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
