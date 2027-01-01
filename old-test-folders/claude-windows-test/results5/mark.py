import json,glob,re
G="https://github.com/"; E=G+"expressjs/express"; B={"express":E,"httpie":G+"httpie/cli","demo":G+"romil569/RepoGuardian-Demo"}
H,D=B["httpie"],B["demo"]; W,U="WRONG","UNSUPPORTED"
X={
"express-q02-I1":(U,"The size, file count and CI file are right. The \"authentication\" part is only the deleted sample app examples/auth; no authentication or permission code of Express changes.",E+"/pull/5492/files"),
"express-q02-I2":(W,"No authentication or permission changes. The only match is examples/auth/index.js, where the body parser import changes (3 lines).",E+"/pull/7550/files"),
"express-q02-I3":(U,"The size and the deletions are right. The \"authentication\" part is only the deleted sample app examples/auth.",E+"/pull/5311/files"),
"express-q02-I5":(U,"The manifest and size are right. The only file deleted is one test, test/express.static.js; no library source file is deleted.",E+"/pull/7551/files"),
"express-q04-I3":(W,"GitHub lists a contributing guide for this repository (the organization's CONTRIBUTING.md) and the Readme links to it. Only the second sentence, no file in the source tree, is true.","community profile API; https://github.com/expressjs/.github/blob/master/CONTRIBUTING.md"),
"express-q04-I4":(W,"The organization's SECURITY.md applies, and the Readme links to it under Security Issues. Only the second sentence is true.","https://github.com/expressjs/.github/blob/master/SECURITY.md"),
"express-q05-I2":(U,"Same reason as 02 I1: the \"authentication\" part is a deleted sample app.",E+"/pull/5492/files"),
"express-q05-I4":(W,"Same reason as 02 I2: no authentication or permission changes.",E+"/pull/7550/files"),
"express-q06-HEAD":(U,"Only #6428 and #6724 (same error) are possible duplicates. The other two groups are different subjects, see below.","issues of the lines below"),
"express-q06-I1":(U,"Same sentence pattern, but two separate requests filed together on purpose: one about OPTIONS responses, one about HEAD to GET.",E+"/issues/2246 and /issues/2247"),
"express-q06-I3":(U,"Both concern res.render(), but the bugs differ: a view name ending in a dot, and a crash when the response was already sent.",E+"/issues/7350 and /issues/7560"),
"express-q07-HEAD":(W,"The count is too low. 10 open issues carry the label \"awaiting more info\"; the app lists only #5249 of them. It does read such labels in the other two repositories.",E+"/labels/awaiting%20more%20info"),
"express-q07-I2":(W,"The report gives the steps (response.download() on /proc/meminfo or /proc/cpuinfo) and the result (empty). /proc implies Linux, and no error occurs. A maintainer agreed without asking for details.",E+"/issues/4944"),
"express-q08-V5":(U,"index.js is right. The other three are sample apps in examples, not entry points of the project.",E+"/tree/master/examples"),
"express-q10-HEAD":(W,"The application object is created in lib/express.js, function createApplication (\"Create an express application\"). lib/application.js holds the methods mixed into it. The right file is listed fourth.",E+"/blob/master/lib/express.js"),
"express-q11-HEAD":(W,"At least two more open issues do: #7560 (\"Since 5.0, View.prototype.render always invokes that callback asynchronously\") and #6711 (app.all('*') worked in v4 and fails in v5).",E+"/issues/7560 and /issues/6711"),
"httpie-q02-I2":(U,"The reasons are true, but the pull request only corrects typos in help texts and a man page (16 changed lines). That does not carry medium risk.",H+"/pull/2029/files"),
"httpie-q07-HEAD":(U,"Four fit. #1202 does not: it gives system, versions, steps and result, and the reporter answered in January 2022. The label is out of date.",H+"/issues/1202"),
}
N={'httpie-q01-HEAD': ("Follows from the app's rule: one issue with strong security wording (#1812) blocks.", 'issues API'), 'httpie-q01-I3': ('#1413: "This behaviour was changed after version 2.4.0." No other open bug report found that reads like this.', 'https://github.com/httpie/cli/issues/1413'), 'httpie-q03-V1': ('Two .key and two .pem files in tests/client_certs.', 'git clone'), 'httpie-q04-HEAD': ('7 pairs, counted from the import statements.', 'git clone, Python ast'), 'httpie-q04-I1': ('httpie with cli, internal, legacy, output and plugins; cli with output; output with plugins.', 'git clone, Python ast'), 'httpie-q04-I2': ('192 of 196 open issues.', 'issues API'), 'httpie-q04-I3': ('165 of 199 open pull requests.', 'pulls API'), 'httpie-q04-I4': ('956 and 613 lines.', 'git clone'), 'httpie-q04-I5': ('Counted from the import statements: 35, 26, 24, 19.', 'git clone, Python ast'), 'httpie-q04-I6': ('25 in comments of Python and Ruby files, tests included. Four more stand in docstrings.', 'git clone'), 'httpie-q06-HEAD': ('Six groups, each listed below, and no more were cut off.', 'issues API, app code'), 'httpie-q06-I3': ('All five are certificate checks that fail although the user trusts the certificate. #1622, the closest match to #1632, is not in the group.', 'https://github.com/httpie/cli/issues/480 and others'), 'httpie-q06-I5': ('A commenter on #1629 says the same: "There is a similar issue already. #1589".', 'https://github.com/httpie/cli/issues/1629'), 'httpie-q08-V3': ('587,883 bytes Python and 5,356 Ruby are 99.1% and 0.9%.', 'git clone'), 'httpie-q08-V5': ('The files exist; the first two are the console scripts in setup.cfg.', 'https://github.com/httpie/cli/blob/master/setup.cfg'), 'httpie-q08-I1': ('Program files per directory, with subdirectories, match: 36, 23, 17, 15, 10, 7.', 'git clone'), 'httpie-q09-HEAD': ('Only #2039 was opened (24 Dec). No issue closed, no merge, no commit, no release. The 9 pull requests opened are not mentioned.', 'issues and pulls API'), 'demo-q04-I3': ('All 14 open issues were last updated on 19 Aug 2026.', 'issues API'), 'demo-q04-I6': ('All 4 open pull requests were last updated on 19 Aug 2026.', 'pulls API'), 'demo-q09-HEAD': ('The last commit, issue and pull request are from 19 Aug 2026.', 'commits and issues API'), 'demo-q10-HEAD': ('#8: "worked in v1.1.0 but stopped after fictional release v1.2.0".', 'https://github.com/romil569/RepoGuardian-Demo/issues/8'), 'demo-q10-H1': ('Commit d9e4f20 at 16:30:34 UTC, issue #8 at 16:31:58 UTC on 19 Aug 2026. Stated as correlation.', 'git log, issues API'), 'httpie-q01-V1': ('Release date and 2 commits match; it says itself that merges were not counted (GitHub: 2).', 'search API, git rev-list')}
N.update({
"express-q01-V1":("Tag, date and 22 commits match. GitHub counts 23 merges, so \"at least 21\" is true.","search API, git rev-list"),
"express-q01-I4":("#2526, #6370, #6579 and #7538 each tie the problem to a version.",E+"/issues"),
"express-q04-I6":("10 files import it. index.js, imported by about 99 files through '..', is not named.","git clone"),
"express-q07-I1":("The whole text is \"@dougwilson should be added to #2237\". Borderline.",E+"/issues/2432"),
"express-q07-I3":("A maintainer asked for a code sample and set the label. System and version matter less for an idea. Borderline.",E+"/issues/5249"),
"express-q09-HEAD":("6, 7, 15, 0 and 15 match.","search API, commits API"),
})
def default(t,b):
    if m:=re.match(r'(Merged|Closed|Opened) #(\d+)',t): return "Title and date match.",f"{b}/issues/{m[2]}"
    if m:=re.match(r'PR #(\d+)',t): return "Title, changed files, line count and importing files match. The risk level is the app's own rating.",f"{b}/pull/{m[1]}"
    if m:=re.match(r'(?:Start with )?[Ii]ssue #(\d+)',t): return "Title and the stated signals or missing details match the issue text. Ratings are the app's own.",f"{b}/issues/{m[1]}"
    if "look alike" in t: return "The issues read alike and concern the same subject. The score is the app's own.",", ".join(f"{b}/issues/{n}" for n in re.findall(r"#(\d+)",t))
    if "latest release" in t: return "Tag, date and counts match.",b+"/releases"
    if re.match(r"\S+ lines \d",t): return "The quoted text stands in those lines.",b
    return "Matches the repository data.",b
names={"express":"expressjs/express","demo":"romil569/RepoGuardian-Demo","httpie":"httpie/cli"}
out={k:[] for k in names}; tot={}; raw={}; seen={}; bad={k:[] for k in names}
for f in sorted(glob.glob("raw-*.json")):
    repo,q=re.match(r"raw-(\w+)-(q\d+)",f).groups(); a=json.load(open(f,encoding="utf8")); out[repo].append(f"\n### {q[1:]}. {a['question']}\n\n| Id | Statement | Mark | Reason | Source |\n|---|---|---|---|---|")
    for i,t in [("HEAD",a["answer"])]+[(k+str(i),s["text"]) for k,n in(("V","verified_facts"),("I","interpretations"),("H","hypotheses")) for i,s in enumerate(a[n],1)]:
        key=f"{repo}-{q}-{i}"; raw[repo]=raw.get(repo,0)+1
        if (repo,t) in seen:
            assert key not in X and key not in N,key
            k2,mk=seen[(repo,t)]; why,src=f"Same statement as {k2}, not counted again.",""
        else:
            if key in X: mk,why,src=X.pop(key); bad[repo].append((q[1:]+" "+i,t,mk,why,src))
            else: mk="correct"; why,src=N.pop(key,None) or default(t,B[repo])
            seen[(repo,t)]=(f"{q[1:]} {i}",mk); tot[(repo,mk)]=tot.get((repo,mk),0)+1
        out[repo].append("| "+" | ".join(c.replace("|","\\|").replace("\n"," ") for c in(i,t,mk if mk=="correct" else f"**{mk}**",why,src))+" |")
assert not X and not N,(X.keys(),N.keys())
s="| Repository | Distinct statements | Correct | Unsupported | Wrong | With repeats |\n|---|---|---|---|---|---|\n"
for r,n in names.items(): c=[tot.get((r,m),0) for m in("correct",U,W)]; s+=f"| {n} | {sum(c)} | {c[0]} ({100*c[0]/sum(c):.0f}%) | {c[1]} | {c[2]} | {raw[r]} |\n"
rules="""Rules, the same for all three repositories:

- **wrong**: a stated fact or number is false. A plain count is wrong if an open item that clearly belongs to it is missing. "RepoGuardian recognized N" only says what was found; items it did not find are listed as missed in RESULTS.md. "Seems to lack X" is wrong if the issue text states X.
- **unsupported**: it goes further than the evidence. "Seems to lack X" is unsupported if X is absent but the report does not need it.
- **correct**: everything else, including weak wording and statements that name their own limit. Priority and risk levels are the app's own ratings; the reasons given for them were checked.
- A statement repeated word for word in another answer counts once.
"""
read=open("github/fetched-at.txt").read().strip()
open("STATEMENTS.md","w",encoding="utf8").write(f"# Every statement, checked against GitHub\n\nGitHub was read at {read}, right after the analyses. HEAD is the headline, V a verified fact, I an interpretation, H a hypothesis. The marks are one reader's judgment.\n\n{s}\n{rules}"+"".join(f"\n## {names[r]}\n"+"\n".join(out[r])+"\n" for r in names))
b="".join(f"\n### {names[r]}\n\n"+"\n".join(f"- **{m.lower()}** ({i}): \"{t}\" {w} ({x})" for i,t,m,w,x in bad[r])+"\n" for r in names)
open("totals.md","w",encoding="utf8").write(s); open("bad.md","w",encoding="utf8").write(b); print(s); print(b)
