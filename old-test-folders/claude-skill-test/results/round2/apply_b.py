D='src/agensi-skill/scripts/'
def ed(n,prs):
    s=open(D+n,encoding='utf-8',newline='').read()
    for a,b in prs:
        assert s.count(a)==1,(s.count(a),a[:90]);s=s.replace(a,b)
    open(D+n,'w',encoding='utf-8',newline='').write(s)
ed('collect.py',[('''    ("quoted_password", re.compile(
''','''    ("url_credentials", re.compile(  # the same, with variables or calls between the strings
        r"""(?<=://)[^\\s"'@/]*["']\\s*\\+[^\\n@]{0,300}["'][^"'@\\n]{3,}(?=@)""")),
    ("quoted_password", re.compile(
''')])
ed('analyze.py',[
('DUPLICATE_MIN = 0.30\nDUPLICATE_STRONG = 0.60\n','DUPLICATE_MIN = 0.28\nDUPLICATE_STRONG = 0.50\nMAX_PAIRS = 10\n'),
('(?:stopped|no longer|used to|previously) work\\w*"','(?:(?:stopped|no longer|used to) work\\w*|previously worked)"'),
('(?:(?:upgrad|updat)\\w+|(?:latest','(?:(?:upgrad|updat)\\w+(?! (?:to|of|in) (?:the|an?|our|my)\\b)|(?:latest'),
('''    r"|\\b(?:starting|beginning)''','''    r"|(?<![\\w.])v?\\d+\\.\\d+(?:\\.\\d+)? (?:\\w+ ){0,3}?(?:breaks|broke|introduced|regress\\w*)\\b"
    r"|\\b(?:starting|beginning)'''),
('''STEERING = re.compile(''','''REGRESSION_TEST = re.compile(r"\\b(?:catch|cover|detect|prevent|avoid|against|guard|test)\\w*\\b[^.\\n]{0,30}$", re.I)
ENVIRONMENT = re.compile(r"<details>.*?(?:</details>|\\Z)|^#+ [^\\n]*(?:version|environment|system info)[^\\n]*\\n.*?(?=^#+ |\\Z)", re.I | re.M | re.S)
SETTING = re.compile(r"^\\s*[\\"\\w.()/ -]{1,30}\\s*[:=]\\s*\\S*\\s*$", re.M)
STEERING = re.compile('''),
('''    # "since Python 3.12" describes the platform, not this project.
    wording = [m for m in CHANGE_TEXT.finditer(text) if not re.search(r"\\d", m.group()) or not PLATFORM.search(re.split(r"v?\\d", m.group())[0])]
''','''    lead = lambda m: text[max(0, m.start() - 40):m.start()]
    # "since Python 3.12" describes the platform, and "tests catch the regression" describes tests.
    wording = [m for m in CHANGE_TEXT.finditer(text) if not (re.search(r"\\d", m.group()) and PLATFORM.search(lead(m) + re.split(r"v?\\d", m.group())[0]))
               and not (m.group().lower() == "regression" and REGRESSION_TEST.search(lead(m)))]
'''),
('''and not PLATFORM.search(before(m))}
''','''and not PLATFORM.search(before(m))}
    named |= {v.group(1).lower() for m in wording for v in VERSION.finditer(m.group())}
'''),
('''def duplicates(issues):
    pool = [i for i in issues if not i["bot"]]
    docs = {i["number"]: Counter(tokens(i["title"]) * 3 + tokens(prose(i["body"])[:1500])) for i in pool}
''','''def vectorize(texts):
    """TF-IDF vectors of unit length. Long or number-heavy words are hashes and build names, so they are dropped."""
    docs = {n: Counter(w for w in tokens(text) if len(w) <= 30 and not re.search(r"\\d.*\\d.*\\d", w)) for n, text in texts.items()}
    df = Counter(word for doc in docs.values() for word in doc)
    vectors = {}
    for number, doc in docs.items():
        weights = {w: (1 + math.log(c)) * math.log(1 + len(docs) / df[w]) for w, c in doc.items()}
        norm = math.sqrt(sum(v * v for v in weights.values())) or 1
        vectors[number] = {w: v / norm for w, v in weights.items()}
    return vectors


def topic(body):
    """What a report says, without code, environment dumps and settings. Inline names stay."""
    body = re.sub(r"(```|~~~).*?(?:\\1|\\Z)", "\\n", visible(ENVIRONMENT.sub("", body)), flags=re.S)
    body = SETTING.sub("", re.sub(r"^(?: {4}|\\t|>).*$|^\\s*(?:File \\".*|Traceback .*)$", "", body, flags=re.M))
    return re.sub(r"https?://\\S+|(?:[\\w.-]*/){2,}[\\w.-]+", " ", body)[:1500]


def duplicates(issues):
    """Pairs whose titles agree and whose bodies agree. One of the two alone mostly finds reports about the same area."""
    pool = [i for i in issues if not i["bot"]]
'''),
('''    df = Counter(word for doc in docs.values() for word in doc)
    vectors = {}
    for number, doc in docs.items():
        weights = {w: (1 + math.log(c)) * math.log(1 + len(docs) / df[w]) for w, c in doc.items()}
        norm = math.sqrt(sum(v * v for v in weights.values())) or 1
        vectors[number] = {w: v / norm for w, v in weights.items()}
    titles = {i["number"]: set(tokens(i["title"])) for i in pool}
''' if False else '''    written = Counter(i["author"] for i in pool)
''','''    written = Counter(i["author"] for i in pool)
@@CUT@@'''),
('''            a, b = vectors[left], vectors[right]
            shared = a.keys() & b.keys()
            if len(shared) < 3:
                continue
            both = titles[left] & titles[right]
            overlap = len(both) / max(1, len(titles[left] | titles[right])) if len(both) > 1 else 0
            score = max(sum(a[w] * b[w] for w in shared), overlap * 0.9)
''','''            a, b, c, d = titles[left], titles[right], bodies[left], bodies[right]
            shared = {w: a.get(w, 0) * b.get(w, 0) + c.get(w, 0) * d.get(w, 0) for w in (a.keys() & b.keys()) | (c.keys() & d.keys())}
            if len(shared) < 3 or (a.keys() == b.keys() and numbered[left] != numbered[right]):
                continue  # titles that differ only in a version number describe two releases
            score = math.sqrt(sum(a[w] * b[w] for w in a.keys() & b.keys()) * sum(c[w] * d[w] for w in c.keys() & d.keys()))
'''),
('sorted(shared, key=lambda w: -a[w] * b[w])[:6]','sorted(shared, key=lambda w: (-shared[w], w))[:6]'),
('p["similarity"])[:20]','p["similarity"])[:MAX_PAIRS]'),
])
s=open(D+'analyze.py',encoding='utf-8',newline='').read()
i=s.index('    df = Counter(word for doc in docs.values() for word in doc)\n    vectors = {}',s.index('def duplicates('));j=s.index('    written = Counter(',i)
s=s[:i]+s[j:]
k=s.index('@@CUT@@');s=s[:k]+'''    titles, bodies = vectorize({i["number"]: i["title"] for i in pool}), vectorize({i["number"]: topic(i["body"]) for i in pool})
    numbered = {i["number"]: re.findall(r"\\d+(?:\\.\\w+)+", i["title"]) for i in pool}
'''+s[k+7:]
s=re.sub('x^','',s) if False else s
open(D+'analyze.py','w',encoding='utf-8',newline='').write(s)
