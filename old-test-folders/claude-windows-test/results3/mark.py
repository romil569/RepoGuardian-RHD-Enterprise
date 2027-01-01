import json,glob,re
G="https://github.com/"; P=G+"psf/requests"; D=G+"romil569/RepoGuardian-Demo"
W,U="WRONG","UNSUPPORTED"
X={
"requests-q01-I2":(W,"The 6 are #6167, #6245, #7443, #7652, #7653, #7658. #6245 is about an upgrade of the reporter's own application server, not a Requests release. #6735 (open; fails on 2.32.3, works on 2.31.0) is a release regression and is missing.",P+"/issues/6245 and /issues/6735"),
"requests-q03-HEAD":(U,"Two of the four, #7638 and #7676, ask for missing regression tests. #7676 says \"This is not a report of a vulnerability\" and #7638 says the fix is already in place.",P+"/issues/7676 and /issues/7638"),
"requests-q05-HEAD":(U,"The first place of #6245 rests on two signals that do not hold (see the next line).",P+"/issues/6245"),
"requests-q05-I1":(U,"No Requests release is involved: the reporter upgraded an application server. The nearest \"similar\" reports are #5348 (empty cookie value) and #7003 (empty or 0 value), which are different bugs.",P+"/issues/6245, /issues/5348, /issues/7003"),
"requests-q05-I3":(U,"The regression is real, but \"similar reports exist\" is not: the only match is #7150, about a None key turned into the text \"None\".",P+"/issues/7653 and /issues/7150"),
"requests-q05-I5":(U,"\"similar reports exist\" does not hold: the matches are #7003 (empty value) and #5388 (\".local\" added to localhost), not multiple_domains(). 6 comments is right.",P+"/issues/7649, /issues/7003, /issues/5388"),
"requests-q07-HEAD":(U,"The count includes #4664, which was judged by the wrong checklist (performance), and 5 of the 8 issues shown do contain a detail listed as missing.","issues of the lines below"),
"requests-q07-I1":(W,"Actual behavior is described: urllib \"picks up and uses these environment proxy settings anyway\".",P+"/issues/2018"),
"requests-q07-I2":(W,"Expected behavior is described: \"Ideally, setting `None` ... would prevent the request preparation from setting its own\" header.",P+"/issues/2109"),
"requests-q07-I3":(W,"Actual behavior is described: get_adapter \"turns url to lowercase in line 637\" and does not do so for the prefix.",P+"/issues/2585"),
"requests-q07-I4":(W,"Actual behavior is described: \"Requests still use the proxy for the request following a 302\".",P+"/issues/3296"),
"requests-q07-I5":(U,"This is a connection error report, not a performance report, so workload and timings are not details it needs. It gives the version (2.18.4), the system and the error.",P+"/issues/4664"),
"requests-q07-I8":(W,"The error message is quoted twice: \"HTTPSConnectionPool(...): Read timed out. (read timeout=10)\".",P+"/issues/5544"),
"requests-q08-V3":(U,"GitHub counts Python 390,577 and Makefile 2,527 bytes, so 99.4%, not 100%. Minor.","api.github.com/repos/psf/requests/languages"),
"requests-q08-I1":(U,"The numbers count program files only, but the text says \"files\": docs holds 26 files, not 2, and src/requests 20, not 19.","git clone at c184a0a"),
"requests-q09-HEAD":(W,"Redirects are handled in src/requests/sessions.py (SessionRedirectMixin.resolve_redirects). models.py lines 841-900 only hold the is_redirect property. sessions.py is listed second.",P+"/blob/main/src/requests/sessions.py"),
"requests-q09-V4":(W,"The quoted text ends with \"rewind_body\", which is not there in the file: line 1164 ends with 'for redirect.\")'. Minor.",P+"/blob/main/src/requests/utils.py"),
"requests-q10-I4":(W,"Same miscount as in question 1: #6245 is counted, #6735 is missing.",P+"/issues/6245 and /issues/6735"),
"requests-q11-I1":(U,"The high priority comes from the two signals of #6245 that do not hold.",P+"/issues/6245"),
}
N={
"requests-q01-V1":("35 pull requests and 35 commits since v2.34.2 (14 May 2026), so \"at least 27\" is true but low.","search API, git rev-list"),
"requests-q10-V1":("Same numbers as question 1: 35 merged, 35 commits.","search API, git rev-list"),
"requests-q01-I1":("The app's own rating. The four issues are open. The rating of #6245 is doubtful, see question 5.","issues API"),
"requests-q10-I3":("The app's own rating. The four issues are open. The rating of #6245 is doubtful, see question 5.","issues API"),
"requests-q03-V1":("Three .pem files in tests/certs. They hold certificates; the four real private keys there (.key files) are not mentioned.","git clone, tests/certs"),
"requests-q04-HEAD":("159 of 180 open issues were last updated more than 30 days ago.","issues API"),
"requests-q04-I1":("159 of 180 open issues; the oldest are #2109, #1737, #2235.","issues API"),
"requests-q04-I2":("74 of 85 open pull requests; the oldest are #5922, #4920, #5748.","pulls API"),
"requests-q04-I3":("models 1185, utils 1164, sessions 920, adapters 748, cookies 625 lines.","git clone"),
"requests-q04-I4":("Counted from the import statements: compat 14, models 11, structures 9, cookies 8.","git clone, Python ast"),
"requests-q04-I5":("9 in src plus 2 in tests (test_testserver.py 97, test_utils.py 565) make 11.","git clone"),
"requests-q04-I6":("certifi, PySocks, pytest-cov, trustme and wheel have no upper limit.","pyproject.toml, requirements-dev.txt"),
"requests-q02-HEAD":("85 open pull requests. #7413 is first by the app's own rules.","pulls API"),
"requests-q06-HEAD":("8 pairs, each listed below, have closely related text.","issues API"),
"requests-q10-HEAD":("#7652 and #7653 both name 2.34.0 as the first bad version.","issues API"),
"requests-q11-HEAD":("Opened #7669 #7672 #7673 #7674 #7675 #7676; closed #7662 #7664 #7672 #7673 #7675; merged #7619 #7660 #7670 #7671; 4 commits, no release.","search and commits API"),
"requests-q07-I6":("Borderline: three code lines are given, but no request, version or system.",P+"/issues/5103"),
"requests-q07-I7":("Borderline: a code fragment and a proposed fix are given, but no version, system or runnable steps.",P+"/issues/5540"),
"demo-q09-H1":("Commit d9e4f20 at 16:30:34 UTC, issue #8 at 16:31:58 UTC on 19 Aug 2026. Stated as correlation.","git log, issues API"),
"demo-q04-I3":("All 14 open issues were last updated on 19 Aug 2026.","issues API"),
"demo-q04-I6":("All 4 open pull requests were last updated on 19 Aug 2026.","pulls API"),
"demo-q10-HEAD":("The last commit, issue and pull request are from 19 Aug 2026.","commits and issues API"),
}
def default(t,repo):
    b=P if repo=="requests" else D
    if m:=re.match(r'(Merged|Closed|Opened) #(\d+)',t): return "Title and date match.",f"{b}/issues/{m[2]}"
    if m:=re.match(r'PR #(\d+)',t): return "Title, changed files, line count and importing files match. The risk level is the app's own rating.",f"{b}/pull/{m[1]}"
    if m:=re.match(r'Issue #(\d+)',t): return "Title and the stated signals or missing details match the issue text. Ratings are the app's own.",f"{b}/issues/{m[1]}"
    if "look alike" in t: return "The issues read alike and concern the same subject. The score is the app's own.",", ".join(f"{b}/issues/{n}" for n in re.findall(r"#(\d+)",t))
    if "latest release" in t: return "Tag, date and counts match.",b+"/releases"
    if " lines " in t: return "The quoted text stands in those lines.",b
    return "Matches the repository data.",b
out={"requests":[],"demo":[]}; tot={}
for f in sorted(glob.glob("raw-*.json")):
    repo,q=re.match(r"raw-(\w+)-(q\d+)",f).groups(); a=json.load(open(f,encoding="utf8")); out[repo].append(f"\n### {q[1:]}. {a['question']}\n\n| Id | Statement | Mark | Reason | Source |\n|---|---|---|---|---|")
    rows=[("HEAD",a["answer"])]+[(k+str(i),s["text"]) for k,n in(("V","verified_facts"),("I","interpretations"),("H","hypotheses")) for i,s in enumerate(a[n],1)]
    for i,t in rows:
        key=f"{repo}-{q}-{i}"
        if key in X: mk,why,src=X.pop(key)
        else: mk="correct"; why,src=N.pop(key,None) or default(t,repo)
        tot[(repo,mk)]=tot.get((repo,mk),0)+1
        out[repo].append("| "+" | ".join(c.replace("|","\\|").replace("\n"," ") for c in(i,t,mk if mk=="correct" else f"**{mk}**",why,src))+" |")
assert not X and not N,(X.keys(),N.keys())
s="| Repository | Statements | Correct | Unsupported | Wrong |\n|---|---|---|---|---|\n"
for r,n in(("requests","psf/requests"),("demo","romil569/RepoGuardian-Demo")): c=[tot.get((r,m),0) for m in("correct",U,W)]; s+=f"| {n} | {sum(c)} | {c[0]} | {c[1]} | {c[2]} |\n"
open("STATEMENTS.md","w",encoding="utf8").write("# Every statement, checked against GitHub\n\nGitHub was read on 30 Dec 2026, 12:51 UTC, a minute after the analyses. HEAD is the headline, V a verified fact, I an interpretation, H a hypothesis.\n\n"+s+"\n## psf/requests\n"+"\n".join(out["requests"])+"\n\n## romil569/RepoGuardian-Demo\n"+"\n".join(out["demo"])+"\n"); open("totals.md","w").write(s); print(s)
