import hashlib
D='src/agensi-skill/scripts/'
def load(n): return open(D+n,encoding='utf-8',newline='').read().split('\n')
def save(n,L):
    s='\n'.join(L);open(D+n,'w',encoding='utf-8',newline='').write(s);print(n,hashlib.sha256(s.encode()).hexdigest())
# (old_start, old_count, new_lines); count 0 = insert after old_start
def patch(n,hunks):
    L=load(n)
    for at,cnt,new in sorted(hunks,key=lambda h:-h[0]):
        i=at-1 if cnt else at
        L[i:i+cnt]=new.split('\n') if isinstance(new,str) else new
    save(n,L)
A=load('analyze.py');C=load('collect.py');R=load('report.py')
def sub(L,ln,a,b):
    assert a in L[ln-1],(ln,L[ln-1][:120]);return L[ln-1].replace(a,b)
patch('analyze.py',[
(28,0,r'''EXCEPTION = re.compile(r"\b[A-Z][A-Za-z]*(?:Error|Exception|Warning)\b")'''),
(43,0,r'''DOC_TITLE = re.compile(r"\b(?:docs?|documentation|docstrings?|readme|typos?|changelog)\b|^document(?:ing)?\b", re.I)'''),
(48,2,r'''    "injection wording": re.compile(r"\b(?:sql|command|shell|template|header|ldap) injection\b|(?:^|[^\w-])XSS(?:$|[^\w-])|\bcross[- ]site scripting\b", re.I),
    "request forgery or traversal wording": re.compile(r"\bSSRF\b|\b(?:path|directory) traversal\b|\b(?:CSRF|XXE)\b[^.\n]{0,40}\b(?:attack|vulnerab|exploit|flaw)|\b(?:attack|vulnerab|exploit|flaw)\w*[^.\n]{0,40}\b(?:CSRF|XXE)\b", re.I),'''),
(56,1,r'''CHANGE_TEXT = re.compile(
    r"\bregression\b(?! (?:tests?|testing|coverage|suite))|\b(?:stopped|no longer|used to|previously) work\w*"
    r"|\b(?:since|after) (?:\w+ ){0,4}?(?:(?:upgrad|updat)\w+|(?:latest|newest|recent|new) (?:update|release|version)|v?\d+\.\d+)"
    r"|\b(?:starting|beginning) (?:with|from|in) (?:\w+ ){0,3}?v?\d+\.\d+|\bas of (?:\w+ ){0,2}?v?\d+\.\d+"
    r"|\b(?:broke\w*|introduced|changed|stopped|fail\w*|work(?:s|ed|ing)?(?: \w+)?) (?:\w+ ){0,2}?(?:in|by|with|on|before|until) (?:\w+ ){0,2}?v?\d+\.\d+"
    r"|\b(?:upgrad|updat|bump|mov|switch)\w* (?:\w+ ){0,3}?(?:from|to) v?\d+\.\d+|\b(?:downgrad\w+|revert\w*|roll\w* back) (?:\w+ ){0,2}?to\b", re.I)'''),
(66,1,r'''    "error output or code": re.compile(r"```|Traceback|^\s{4,}\S|[A-Za-z]+(?:Error|Exception|Warning)\b|\b(?i:error|message|output)\s*:|\bERR_\w+|\b[45]\d\d (?:error|status)|\bstatus(?: code)? [45]\d\d", re.M),'''),
(91,0,r'''def prose(body):
    """Visible text without code, tracebacks, quoted mail and inline literals. Rules about meaning read only this."""
    body = re.sub(r"(```|~~~).*?(?:\1|\Z)", "\n", visible(body), flags=re.S)
    body = re.sub(r"^(?: {4}|\t|>).*$|^\s*(?:File \".*|Traceback .*|at \S+\(.*)$|`[^`\n]*`", " ", body, flags=re.M)
    return re.sub(r"https?://\S+|(?:[\w.-]*/){2,}[\w.-]+", " ", body)

'''),
(110,0,r'''    if DOC_TITLE.search(title):
        return "documentation", "title wording"'''),
(126,1,sub(A,126,'>= 3 else','>= (3 if classify(issue)[1] == "label" else 4) else')),
(131,1,r'''    text = f"{issue['title']}\n{prose(issue['body'])}"'''),
(140,2,r'''    text = f"{issue['title']}\n{prose(issue['body'])}"
    # "since Python 3.12" describes the platform, not this project.
    wording = [m for m in CHANGE_TEXT.finditer(text) if not re.search(r"\d", m.group()) or not PLATFORM.search(re.split(r"v?\d", m.group())[0])]
    if not wording:'''),
(163,1,r'''    docs = {i["number"]: Counter(tokens(i["title"]) * 3 + tokens(prose(i["body"])[:1500])) for i in pool}
    errors = {i["number"]: set(EXCEPTION.findall(text_of(i))) for i in pool}
    source = {i["number"]: (i["author"], when(i["created_at"])) for i in pool}'''),
(169,0,r'''    written = Counter(i["author"] for i in pool)'''),
(183,0,r'''            if errors[left] and errors[right] and not errors[left] & errors[right]:
                score *= 0.6  # they report different exceptions
            if source[left][0] and written[source[left][0]] <= len(pool) / 2 and source[left][0] == source[right][0] and abs(source[left][1] - source[right][1]) <= timedelta(days=7):
                score *= 0.6  # one person filing several reports in a week usually means several problems'''),
(214,1,r'''    text_only = {f["path"] for f in detail["files"] if f.get("code_lines") == 0 and SOURCE.search(f["path"])}
    source = [p for p in files if SOURCE.search(p) and not TEST.search(p) and p not in text_only]'''),
(223,1,sub(A,223,'not TEST.search(p)]','not TEST.search(p) and p not in text_only]')),
(362,1,sub(A,362,'len(security) > 1 or security[0] == "vulnerability identifier" else','len(set(security) - {"vulnerability identifier"}) > 1 else')),
(382,1,sub(A,382,'if SOURCE.search(f["path"]):','if SOURCE.search(f["path"]) and not TEST.search(f["path"]):')),
])
patch('collect.py',[
(54,0,r'''    ("url_credentials", re.compile(  # the same, split over joined string literals
        r"""(?<=://)[^\s"'@/]*["'](?:\s*[+\\]?\s*[rfbuRFBU]?["'][^"'\n]*["'])*?\s*[+\\]?\s*[rfbuRFBU]?["'][^"'@\n]*(?=@)""")),
    ("quoted_password", re.compile(
        r"""(?i)(?:\b|_)(?:passw(?:or)?d|passphrase|pwd)["']?\s*[:=]\s*["'](?!(?:your|my|some|the|test|example|dummy|fake|user|pass|secret|changeme|x{3}|\*{3}|<|\$|\{|%))[^"'\s]{6,}["']""")),'''),
(236,0,r'''def code_lines(patch) -> int | None:
    """Changed lines that look like code rather than comments, docstrings or blanks. None when GitHub sent no patch."""
    if patch is None:
        return None
    changed = [line[1:].strip() for line in patch.split("\n") if line[:1] in "+-" and line[:3] not in ("+++", "---")]
    prose = re.compile(r"#|//|/\*|\*|<!--|\"{3}|'{3}|>>>|\.\.|:(?:param|type|returns?|rtype|raises?)\b|[A-Za-z`][^=(){};\[\]]*$")
    keyword = re.compile(r"(?:else|try|finally|return|break|continue|pass|raise|import|from|yield|end|do|if|for|while|del|assert|global)\b")
    return sum(1 for line in changed if line and (keyword.match(line) or not prose.match(line)))

'''),
(244,1,sub(C,244,'"deletions": f["deletions"],','"deletions": f["deletions"], "code_lines": code_lines(f.get("patch")),')),
(289,1,sub(C,289,'"license": (meta','"pr_policy": meta.get("pull_request_creation_policy"), "license": (meta')),
(374,1,sub(C,374,'"%Y-%m-%d")','"%Y-%m-%dT%H:%M:%SZ")')),
])
patch('report.py',[
(72,0,r'''            if "vulnerability identifier" in issue["security"]:
                rec(f"Check what {here} says about a published vulnerability", "Interpretation", why, here, "Medium", "It names a public vulnerability ID. It may ask for tests or cleanup rather than report a new problem.")
                continue'''),
(94,1,sub(R,94,'in f["duplicate_pairs"][:1]:','in [p for p in f["duplicate_pairs"] if p["strength"] == "strong"][:1]:')),
(96,1,sub(R,96,'"Medium" if pair["strength"] == "strong" else "Low",','"Medium",')),
(138,0,r'''            self.add("Pairs with similar wording, for a reader to confirm. Many will not be duplicates.", "")'''),
(155,0,r'''        if repo.get("pr_policy") == "collaborators_only":
            self.add("GitHub is set to let only collaborators open pull requests here.", "")'''),
(191,1,sub(R,191,'". Handle them privately."','". If one describes an unfixed problem, handle it privately."')),
])
