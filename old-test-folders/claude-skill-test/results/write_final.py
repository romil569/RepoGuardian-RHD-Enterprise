import re
p='results/final/report.md';t=open(p,encoding='utf-8').read()
B='https://github.com/psf/requests'
SHA=re.search(r'/blob/([0-9a-f]{40})/',t).group(1)
i=lambda n:f'[#{n}]({B}/issues/{n})';q=lambda n:f'[#{n}]({B}/pull/{n})';r=lambda v:f'[{v}]({B}/releases/tag/{v})';f=lambda x:f'[`{x}`]({B}/blob/{SHA}/{x})'
cmp=f'[35 commits]({B}/compare/v2.34.2...main)'
def passage(start,new):
    global t
    m=re.search(r'^\[AGENT: '+start+r'.*?\]$',t,flags=re.M);assert m,start;t=t[:m.start()]+new+t[m.end():]
summary=f"""Requests is a widely used Python HTTP library ({f('README.md')}). The code is still maintained: `main` last changed 1 day before collection. The backlog is not keeping pace: 140 of 179 open issues have had no update for 90 days, and the median open pull request is 760 days old.

**Act first on the 2.34 regressions.** {i(7652)} reports that uploading a `NamedTemporaryFile` fails on 2.34.x with Python 3.12+. The fix, {q(7502)}, was merged on 2026-06-08, after the latest release {r('v2.34.2')} (2026-05-14), so it is on `main` but in no release. {i(7653)} reports a related 2.34 change that sends wrong query parameters without an error, and the check it describes is still in {f('src/requests/utils.py')}. Fix #7653, then publish a release.

**Then fix three small Digest authentication bugs together:** {i(7648)}, {i(7651)} and {i(7661)}. Commenters link ready branches but say only collaborators can open pull requests here.

The biggest evidence gap: changed files were read for 20 of 86 collected pull requests, so most of the PR backlog is unassessed."""
passage('three to five',summary)
overview=f"""**Fact:** The README describes a simple HTTP library with sessions and cookies, TLS verification, Basic and Digest authentication, proxies, streaming and timeouts ({f('README.md')}). It needs Python 3.10 or later and depends on `urllib3`, `certifi`, `idna` and `charset_normalizer` ({f('pyproject.toml')}).

**Interpretation, from file names and the PRs read:** {f('src/requests/api.py')} holds the simple functions, {f('src/requests/sessions.py')} the session logic, {f('src/requests/models.py')} the request and response objects, and {f('src/requests/adapters.py')} the connection to `urllib3`. {f('src/requests/auth.py')}, {f('src/requests/cookies.py')} and {f('src/requests/utils.py')} support them. Tests are in `tests/`, and most behaviour appears to be covered by {f('tests/test_requests.py')} and {f('tests/test_utils.py')}."""
passage('what the project does',overview)
dups=f"""**Read by hand.** Of the 12 pairs the rule found, {i(3759)} / {i(6890)} and {i(3829)} / {i(6886)} describe the same problem. {i(5316)} / {i(7040)} and {i(5011)} / {i(5153)} may be related. The other eight are different problems, even where they touch the same function. For example, #7648, #7651 and #7661 are three separate Digest bugs.

**Interpretation: same symptom in different words, not found by the rule.**

- {i(6735)} and {i(7188)}: IPv6 zone addresses that worked in 2.31.0 fail in 2.32.x. {i(6282)} and {i(6808)} are other zone identifier bugs.
- {i(5348)} and {i(5950)}: reading a cookie with an empty value raises `KeyError`. Both suggest the same one-line fix.
- {i(4687)} and {i(5503)}, with {i(3186)}: `Response.content` joins 10 KB chunks, which is slow and uses extra memory.
- {i(5217)} and {i(7122)}, with {i(5449)}: a cookie policy set on a session is ignored.
- {i(4871)} and {i(5000)}: `no_proxy` is ignored when `proxies` is passed explicitly."""
passage('read the issue titles',dups)
# thin-report correction
t=t.replace('\n## 6. Pull request risks',f"""
**Correction after reading:** only {i(5540)} clearly needs more detail. {i(7635)} and {i(6255)} are documentation requests, {i(7630)} is a self-explanatory typing fix, and {i(6167)} quotes its exact error.

## 6. Pull request risks""",1)
t=t.replace("\nRisk says how carefully to review a change.",f"""
**Corrections after reading the patches:**

- {q(7051)}: **low** (rule said high: the source change is about ten lines in {f('src/requests/cookies.py')} with new tests, and the dependency is one development-only line). It still has merge conflicts and requested changes. It addresses the bug in {i(7649)}.
- {q(7184)} and {q(7413)}: **medium** stands. Both change the Digest header in {f('src/requests/auth.py')}, so review them together.
- {q(7439)}: **low** (rule said medium: the patch only edits a docstring).
- Several "same source files" notes rest on a shared test file only, such as {q(7051)} with {q(7184)}.
- {q(5221)} would hide passwords in the errors described in {i(5021)}, but it has merge conflicts.

Risk says how carefully to review a change.""",1)
t=t.replace("\nThese are correlations in wording and timing.",f"""
**Read by hand:** {i(7652)}, {i(7653)}, {i(7658)}, {i(6167)} and {i(4123)} do describe a change in behaviour between Requests versions. {i(7638)}, {i(7627)}, {i(4323)}, {i(6245)} and {i(2235)} do not. The rule missed {i(7040)}, {i(6735)} and {i(7188)}, which each name a version where the behaviour changed.

On {i(7658)}, a maintainer replied that current behaviour matches roughly the last 15 years apart from a brief period in 2.32.x, and that the underlying contention with OpenSSL 3 is unexplained. The cause is **unknown**.

These are correlations in wording and timing.""",1)
t=t.replace("\n## 9. Prioritized recommendations",f"""
**Read by hand:** {i(7638)} is **P3** (rule said P1: it asks for test coverage of an already fixed vulnerability, so it needs no private handling). {i(5411)} and {i(5746)} matched incidental text, not a security report. {i(5021)} describes passwords appearing in error messages, and {i(4486)} asks for a way to block redirects from HTTPS to HTTP. Both are already public.

## 9. Prioritized recommendations""",1)
def rec(n,title,basis,why,ev,conf,lim): return f"### R{n}. {title}\n\n- **Basis:** {basis}\n- **Why:** {why}\n- **Evidence:** {ev}\n- **Confidence:** {conf}\n- **Limits:** {lim}\n"
recs="\n".join([
rec(1,"Fix the query parameter regression, then publish a release","Interpretation",f"{i(7653)} reports that some mapping objects lose their value in the URL without any error since 2.34.0. The fix for the file upload regression in {i(7652)} is already merged in {q(7502)} but unreleased. `main` is {cmp} ahead of {r('v2.34.2')}.",f"{i(7652)}, {i(7653)}, {q(7502)}, {r('v2.34.2')}, {f('src/requests/utils.py')}","High that the fix is merged and unreleased. Medium that #7653 still needs fixing","Nothing was run here. Test both examples on `main` and on 2.34.2 first."),
rec(2,"Fix the three Digest authentication parsing bugs in one pass","Interpretation","Each report has a short reproduction and names a small parsing step: spaces after a comma, spaces around `=`, and the word \"digest\" inside another scheme's header. Commenters link branches with tests.",f"{i(7648)}, {i(7651)}, {i(7661)}, {f('src/requests/auth.py')}, {f('src/requests/utils.py')}","Medium","The linked branches were not reviewed. These are three separate bugs, so keep a test for each. Check for overlap with "+q(7184)+" and "+q(7413)+"."),
rec(3,"Decide how outside fixes should reach the project","Interpretation","Commenters on several recent issues say they have a fix but cannot open a pull request because only collaborators may. Meanwhile 84 open non-draft pull requests have a median age of 760 days.",f"{i(7648)}, {i(7649)}, {i(7651)}, {i(7661)}","Medium","The restriction is reported by commenters. The repository setting itself was not collected, and it may be deliberate."),
rec(4,"Merge the discussion of clear duplicates","Interpretation","Two pairs describe the same behaviour, and one of them has an issue that is already closed. Five more groups in section 5 look the same but use different words.",f"{i(3759)} and {i(6890)}, {i(3829)} and {i(6886)}, {i(5348)} and {i(5950)}, {i(6735)} and {i(7188)}","Medium","Based on reading the reports, not on reproducing them. Confirm before closing any."),
])
t=re.sub(r'(## 9\. Prioritized recommendations\n\n).*?(?=\n## 10\.)',lambda m:m.group(1)+recs,t,flags=re.S)
open(p,'w',encoding='utf-8',newline='\n').write(t)
