import json,glob,re
G="https://github.com/"; B={"requests":G+"psf/requests","httpie":G+"httpie/cli","demo":G+"romil569/RepoGuardian-Demo"}
P,H,D=B["requests"],B["httpie"],B["demo"]; W,U="WRONG","UNSUPPORTED"
X={
# psf/requests
"requests-q01-I2":(W,"The 6 are #6167, #6735, #7443, #7652, #7653, #7658, and all six do read like regressions. #7188 is missing: \"failing with the latest Request module the issue is not seen with requests-2.31.0\". So there are at least 7.",P+"/issues/7188"),
"requests-q03-HEAD":(W,"The four listed fit, but the count is too low. #7629 (an \"attacker-influenced hostname can escape a proxy meant to inspect traffic\") and #5131 (\"may cause bugs or/and security vulnerabilities\") are open and have security wording too.",P+"/issues/7629 and /issues/5131"),
"requests-q04-I6":(W,"The five named have no upper limit, but pyproject.toml lists more without one: pytest-mock, pytest-xdist, pytest>=3, pyright, typing_extensions, chardet, cryptography, PyOpenSSL (dependency-groups). The third check marked this line correct; that was my oversight.",P+"/blob/main/pyproject.toml"),
"requests-q06-HEAD":(W,"The app found 9 groups and shows 8, without saying that the list is cut. The ninth, #6131 and #7209 (trailing dot in host names, same example site), is a real match.",P+"/issues/6131 and /issues/7209; app code, limit=8"),
"requests-q07-HEAD":(U,"Two of the six (#3186, #7630) do not lack details a maintainer needs, see below.","issues of the lines below"),
"requests-q07-I1":(U,"This is a suggestion about a buffer size in the code, with a link to the exact line and commit. No error occurs, so an error message, a system or steps are not details it needs. The maintainers discussed it without asking.",P+"/issues/3186"),
"requests-q07-I6":(W,"The expected behavior is stated: the annotation \"misses that `chunk_size` can be `None`\". It also links to a finished fix, and helpers started without a question.",P+"/issues/7630"),
# httpie/cli
"httpie-q02-HEAD":(W,"The changed files of #1494 were not read. Its rating comes from the description only (\"mentions ...\"). Of the 25 pull requests whose files were read, the app itself rates #2022 highest.",H+"/pull/1494; app data"),
"httpie-q02-I1":(U,"The pull request changes one version number in .github/workflows/benchmark.yml (2 changed lines). The matching words stand in Dependabot's quoted release notes and standard footer, not in the change.",H+"/pull/1494/files"),
"httpie-q02-I2":(W,"Authentication is not mentioned. The only match for \"auth\" is \"Co-Authored-By\". \"Security\" and \"Dependencies\" are rows of a score table. The pull request only adds four guidance files for AI tools.",H+"/pull/1971"),
"httpie-q02-I4":(U,"The words come from a note about failing CI jobs (\"pyOpenSSL digest authentication\"), and the text says \"No unrelated CI or dependency changes have been added\". The code change is 2 lines in the XML formatter.",H+"/pull/1968"),
"httpie-q02-I5":(W,"Authentication is not mentioned. The only match for \"auth\" is \"Authored with OpenAI Codex\". The code change is 1 line in the JSON formatter.",H+"/pull/1959"),
"httpie-q02-I6":(U,"It does change one CI file, but \"authentication\" is only the name of a skipped test and \"dependency\" only explains why tests failed. The code change is 3 lines in man_pages.py. The evidence does not carry medium risk.",H+"/pull/1908"),
"httpie-q03-HEAD":(W,"At least three more open issues have clear security wording: #2039 \"fix(security): enable TLS verification\" (names MITM attacks and CWE-295), #1588 (PYSEC-2023-242) and #1597 (\"has few vulnerabilities\").",H+"/issues/2039, /issues/1588, /issues/1597"),
"httpie-q05-I2":(U,"Similar reports exist, but the discussion is not active: 9 comments, the last on 12 Nov 2024.",H+"/issues/1202"),
"httpie-q05-I3":(U,"Similar reports exist (#1632), but the discussion is not active: 7 comments, one since July 2025, the last on 5 Jan 2026.",H+"/issues/1622"),
"httpie-q05-I4":(U,"The similar report is real (#1834), but the discussion is not active: 6 comments, the last on 5 Jun 2026. Borderline.",H+"/issues/1640"),
"httpie-q07-HEAD":(U,"Only #1338 really lacks details. The other five are wrong or judged by a checklist that does not fit, see below.","issues of the lines below"),
"httpie-q07-I1":(W,"The expected behavior is stated: \"Either allow request items to be specified before URL or improve the error message.\" It is a usability request, so steps, system and version are not needed.",H+"/issues/239"),
"httpie-q07-I3":(W,"The step (click the copy button), the result and the expected text (\"just copy the choco install httpie\") are all given. The maintainer answered \"Thanks for report, we'll look into it\".",H+"/issues/1417"),
"httpie-q07-I4":(W,"The steps are given: copy the quoted curl command, paste it in the URL bar, \"it will not detect the URL\". A screenshot is included.",H+"/issues/1587"),
"httpie-q07-I5":(U,"The report says that release 3.2.3 has no binary and no .deb file, with a link. That is complete. Steps, a system or an error message do not apply.",H+"/issues/1589"),
"httpie-q07-I6":(U,"This asks for a new release and links to #1639, which holds the bug details. Steps, a system or an error message do not apply.",H+"/issues/1701"),
"httpie-q10-HEAD":(W,"Sessions are handled in httpie/sessions.py (class Session, get_httpie_session). The file named holds the \"httpie cli sessions upgrade\" command and imports from it. The right file is listed third.",H+"/blob/master/httpie/sessions.py"),
# demo
"demo-q01-I4":(W,"The 3 are #1, #2 and #8. #10 also describes something that worked before: \"This started after the recent upload handler refactor.\" So there are 4. The earlier wording (\"mention a release or upgrade\") did not cover #10; the new wording does.",D+"/issues/10"),
}
N={
"requests-q01-V1":("35 pull requests and 35 commits since v2.34.2 (14 May 2026), so \"at least 27\" is true but low.","search API, git rev-list"),
"requests-q01-I1":("#5021, #6735 and #7443. The rating is the app's own; its reasons hold.","issues API"),
"requests-q02-HEAD":("85 open pull requests. The files of #7413 were read; it is first by the app's own rules (equal with #7184).","pulls API"),
"requests-q03-V1":("Four .key and three .pem files in tests/certs.","git clone"),
"requests-q03-I1":("It names CVE-2026-25645, but asks for a missing test; the fix is in place. \"Some security wording\" holds.",P+"/issues/7638"),
"requests-q03-I2":("It names CVE-2026-25645, but says \"This is not a report of a vulnerability\". \"Some security wording\" holds.",P+"/issues/7676"),
"requests-q04-HEAD":("159 of 180 open issues were last updated more than 30 days ago.","issues API"),
"requests-q04-I1":("159 of 180 open issues.","issues API"),
"requests-q04-I2":("74 of 85 open pull requests.","pulls API"),
"requests-q04-I3":("models 1185, utils 1164, sessions 920, adapters 748, cookies 625 lines.","git clone"),
"requests-q04-I4":("Counted from the import statements: 14, 11, 9, 8.","git clone, Python ast"),
"requests-q04-I5":("9 in src plus 2 in tests make 11.","git clone"),
"requests-q05-I1":("Works on 2.31.0, fails on 2.32.x. A similar report exists (#7188), though the app's own match is #6860, which has another cause.",P+"/issues/6735"),
"requests-q05-I4":("#7648 is about spaces in the same digest header. 5 comments between 21 Nov and 8 Dec 2026.",P+"/issues/7651"),
"requests-q06-I4":("Both are IPv6 name lookup failures. The causes differ, and the closest report, #7188, is not in the group.",P+"/issues/6735 and /issues/6860"),
"requests-q07-I2":("Borderline: code lines and the error are given, but no request, version or system.",P+"/issues/5103"),
"requests-q07-I3":("A maintainer agrees: \"I still don't understand your problem\".",P+"/issues/5540"),
"requests-q07-I4":("A maintainer agrees: he asked to \"clarify what you believe is wrong in this case\".".replace("he asked","the reply asks"),P+"/issues/6102"),
"requests-q07-I5":("Borderline: a debugger session is shown, but no error message, system or runnable steps.",P+"/issues/7188"),
"requests-q08-I1":("Program files per directory match: 19, 13, 2, 2, 1.","git clone"),
"requests-q09-HEAD":("Opened #7669 #7672 #7673 #7674 #7675 #7676; closed #7662 #7664 #7672 #7673 #7675; merged #7619 #7660 #7670 #7671; 4 commits, no release.","issues and commits API"),
"requests-q10-HEAD":("Lines 121-180 hold SessionRedirectMixin with get_redirect_target; resolve_redirects follows at line 186.",P+"/blob/main/src/requests/sessions.py"),
"requests-q11-HEAD":("#7652 and #7653 both name 2.34.0 as the first bad version.","issues API"),
"httpie-q01-HEAD":("Follows from the app's rule: one issue with strong security wording (#1812) blocks.","issues API"),
"httpie-q01-V1":("Release date and 2 commits match. GitHub counts 2 merged pull requests (#1607, #1611), so \"at least 0\" is true but says nothing.","search API, git rev-list"),
"httpie-q01-I3":("#1413: \"This behaviour was changed after version 2.4.0.\" No other open bug report found that reads like this.",H+"/issues/1413"),
"httpie-q02-I3":("8 lines in httpie/sessions.py, no test changed, imported by 7 files.",H+"/pull/2022/files"),
"httpie-q03-V1":("Two .key and two .pem files in tests/client_certs.","git clone"),
"httpie-q04-HEAD":("7 pairs, counted from the import statements.","git clone, Python ast"),
"httpie-q04-I1":("httpie with cli, internal, legacy, output and plugins; cli with output; output with plugins.","git clone, Python ast"),
"httpie-q04-I2":("192 of 196 open issues.","issues API"),
"httpie-q04-I3":("165 of 199 open pull requests.","pulls API"),
"httpie-q04-I4":("956 and 613 lines.","git clone"),
"httpie-q04-I5":("Counted from the import statements: 35, 26, 24, 19.","git clone, Python ast"),
"httpie-q04-I6":("25 in comments of Python and Ruby files, tests included. Four more stand in docstrings.","git clone"),
"httpie-q06-HEAD":("Six groups, each listed below, and no more were cut off.","issues API, app code"),
"httpie-q06-I3":("All five are certificate checks that fail although the user trusts the certificate. #1622, the closest match to #1632, is not in the group.",H+"/issues/480 and others"),
"httpie-q06-I5":("A commenter on #1629 says the same: \"There is a similar issue already. #1589\".",H+"/issues/1629"),
"httpie-q07-I2":("The maintainer agrees: he asked for the log file and the environment.".replace("he asked","the reply asks"),H+"/issues/1338"),
"httpie-q08-V3":("587,883 bytes Python and 5,356 Ruby are 99.1% and 0.9%.","git clone"),
"httpie-q08-V5":("The files exist; the first two are the console scripts in setup.cfg.",H+"/blob/master/setup.cfg"),
"httpie-q08-I1":("Program files per directory, with subdirectories, match: 36, 23, 17, 15, 10, 7.","git clone"),
"httpie-q09-HEAD":("Only #2039 was opened (24 Dec). No issue closed, no merge, no commit, no release. The 9 pull requests opened are not mentioned.","issues and pulls API"),
"httpie-q11-HEAD":("Open issues only name 3.2.0 in #1404, a packaging question.","issues API"),
"httpie-q11-H1":("3.2.0 came out on 5 May 2022 at 20:34 UTC, #1388 was opened on 6 May at 06:38 UTC, shows 3.2.0 and was fixed in 3.2.1.",H+"/issues/1388"),
"httpie-q11-H2":("Committed 5 May 2022, the evening before #1388. Stated as correlation.",H+"/commit/2142ae6"),
"httpie-q11-H3":("Committed 5 May 2022, the evening before #1388. Stated as correlation, but it only changes the contributor list, so it is a poor lead.",H+"/commit/9e1c0b9"),
"demo-q04-I3":("All 14 open issues were last updated on 19 Aug 2026.","issues API"),
"demo-q04-I6":("All 4 open pull requests were last updated on 19 Aug 2026.","pulls API"),
"demo-q09-HEAD":("The last commit, issue and pull request are from 19 Aug 2026.","commits and issues API"),
"demo-q10-HEAD":("#8: \"worked in v1.1.0 but stopped after fictional release v1.2.0\".",D+"/issues/8"),
"demo-q10-H1":("Commit d9e4f20 at 16:30:34 UTC, issue #8 at 16:31:58 UTC on 19 Aug 2026. Stated as correlation.","git log, issues API"),
}
def default(t,b):
    if m:=re.match(r'(Merged|Closed|Opened) #(\d+)',t): return "Title and date match.",f"{b}/issues/{m[2]}"
    if m:=re.match(r'PR #(\d+)',t): return "Title, changed files, line count and importing files match. The risk level is the app's own rating.",f"{b}/pull/{m[1]}"
    if m:=re.match(r'(?:Start with )?[Ii]ssue #(\d+)',t): return "Title and the stated signals or missing details match the issue text. Ratings are the app's own.",f"{b}/issues/{m[1]}"
    if "look alike" in t: return "The issues read alike and concern the same subject. The score is the app's own.",", ".join(f"{b}/issues/{n}" for n in re.findall(r"#(\d+)",t))
    if "latest release" in t: return "Tag, date and counts match.",b+"/releases"
    if re.match(r"\S+ lines \d",t): return "The quoted text stands in those lines.",b
    return "Matches the repository data.",b
names={"demo":"romil569/RepoGuardian-Demo","requests":"psf/requests","httpie":"httpie/cli"}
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

- **wrong**: a stated fact or number is false. A count is wrong if an open item that clearly belongs to it is missing. "Seems to lack X" is wrong if the issue text states X.
- **unsupported**: it goes further than the evidence. "Seems to lack X" is unsupported if X is absent but the report does not need it. "Active discussion" is unsupported if nobody commented in the last six months.
- **correct**: everything else, including weak wording and statements that name their own limit. Priority and risk levels are the app's own ratings; the reasons given for them were checked.
- A statement repeated word for word in another answer counts once.
"""
read=open("github/fetched-at.txt").read().strip()
open("STATEMENTS.md","w",encoding="utf8").write(f"# Every statement, checked against GitHub\n\nGitHub was read at {read}, right after the analyses. HEAD is the headline, V a verified fact, I an interpretation, H a hypothesis. The marks are one reader's judgment.\n\n{s}\n{rules}"+"".join(f"\n## {names[r]}\n"+"\n".join(out[r])+"\n" for r in names))
b="".join(f"\n### {names[r]}\n\n"+"\n".join(f"- **{m.lower()}** ({i}): \"{t}\" {w} ({x})" for i,t,m,w,x in bad[r])+"\n" for r in names)
open("totals.md","w",encoding="utf8").write(s); open("bad.md","w",encoding="utf8").write(b); print(s); print(b)
