import json,re,glob,os
from datetime import datetime as D
L=lambda n:json.load(open(f"check/{n}.json",encoding="utf8")); T=lambda s:D.fromisoformat(s.replace("Z","+00:00"))
rel=T("2026-05-14T00:00:00Z"); rels=json.load(open("real-requests-releases.json",encoding="utf8")); r0=max(rels,key=lambda r:r["published_at"]); print("latest release",r0["tag_name"],r0["published_at"])
P=T(r0["published_at"]); m=L("merged-since")["items"]; mm=[x for x in m if T(x["pull_request"]["merged_at"])>P]; print("PRs merged after release",len(mm),"| total_count",L("merged-since")["total_count"])
c=L("commits-since"); print("commits after release",len([x for x in c if T(x["commit"]["committer"]["date"])>P]), "of",len(c))
fetched=T("2026-12-30T12:14:54Z")
import datetime; wk=fetched-datetime.timedelta(days=7)
cw=L("closed-week")["items"]; ow=L("opened-week")["items"]
print("closed issues 7d",[x["number"] for x in cw if "pull_request" not in x and T(x["closed_at"])>=wk]); print("opened issues 7d",[x["number"] for x in ow if "pull_request" not in x and T(x["created_at"])>=wk])
print("merged 7d",[(x["number"],x["pull_request"]["merged_at"]) for x in mm if T(x["pull_request"]["merged_at"])>=wk]); print("commits 7d",len([x for x in c if T(x["commit"]["committer"]["date"])>=wk]))
al=json.load(open("real-requests-issues-and-pulls-open.json",encoding="utf8")); mo=fetched-datetime.timedelta(days=30)
print("stale issues",sum(1 for x in al if "pull_request" not in x and T(x["updated_at"])<mo),"stale PRs",sum(1 for x in al if "pull_request" in x and T(x["updated_at"])<mo))
old=sorted((x["updated_at"],x["number"],"pr" if "pull_request" in x else "issue") for x in al); print("oldest updated issues",[y for y in old if y[2]=="issue"][:3],"prs",[y for y in old if y[2]=="pr"][:3])
S={os.path.basename(f).replace("__","/") if not f.endswith("__init__.py") and "____" not in f else os.path.basename(f):f for f in glob.glob("check/src/*")}
for f in sorted(glob.glob("check/src/*.py")):
    n=open(f,encoding="utf8").read().count("\n"); 
    if n>=600: print("  long",os.path.basename(f),n)
print("TODO|FIXME|XXX|HACK in .py outside tests:"); k=0
for f in sorted(glob.glob("check/src/*.py")):
    for i,l in enumerate(open(f,encoding="utf8"),1):
        if re.search(r"#.*\b(TODO|FIXME|XXX|HACK)\b",l): k+=1; print("  ",os.path.basename(f),i,l.strip()[:90])
print(k)
for t in("compat","models","structures","cookies"):
    files=[os.path.basename(f) for f in glob.glob("check/src/*.py") if re.search(rf"^\s*from (?:\.|requests\.|\.\w+\.)?{t} import|^\s*from (?:\.|requests) import [^\n]*\b{t}\b|^\s*import requests\.{t}\b",open(f,encoding="utf8").read(),re.M)]; print(t,"imported by",len(files),files)
print(re.search(r"dependencies = \[.*?\]",open("check/src/pyproject.toml",encoding="utf8").read(),re.S).group(0)); print(re.search(r"optional-dependencies\].*?\n\n",open("check/src/pyproject.toml",encoding="utf8").read(),re.S).group(0))
print(open("check/src/README.md",encoding="utf8").read().split("\n")[25][:260])
for n in(7413,7184,7065,7213,7415,7051):
    fs=L(f"pr-{n}-files"); p=L(f"pr-{n}"); print("PR",n,p["state"],p["title"],sum(x["additions"]+x["deletions"] for x in fs),[x["filename"] for x in fs])
