import json,re,ast,os,subprocess,datetime as dt
from collections import Counter
L=lambda n:json.load(open("github/"+n,encoding="utf8")); T=lambda s:dt.datetime.fromisoformat(s.replace("Z","+00:00"))
flat=lambda n:[x for p in L(n) for x in p]; now=T(open("github/fetched-at.txt").read().strip()); print("read at",now)
import urllib.request
R=json.load(urllib.request.urlopen("http://127.0.0.1:8000/api/repositories")); R=R if isinstance(R,list) else R.get("items") or R["repositories"]
for x in R: print("APP",{k:v for k,v in x.items() if "count" in k or k in("full_name","sync_state")})
for r in("requests","httpie","demo"):
    print("\n=====",r); rp=L(r+"-repo.json"); print(repr(rp["description"]),rp["language"],L(r+"-languages.json"))
    rel=flat(r+"-releases.json"); print("releases",[(x["tag_name"],x["published_at"],x["prerelease"]) for x in rel[:4]]); P=T(rel[0]["published_at"])
    g=lambda *a:subprocess.run(["git","-C","github/clone-"+r,*a],capture_output=True,text=True,encoding="utf8").stdout.strip()
    print("HEAD",g("log","-1","--format=%h %cI %s"),"| tag..HEAD",g("rev-list","--count",rel[0]["tag_name"]+"..HEAD"),"no merges",g("rev-list","--count","--no-merges",rel[0]["tag_name"]+"..HEAD"),"| commits after release date",sum(T(x["commit"]["committer"]["date"])>P for x in L(r+"-commits.json")),"last 7d",[(x["sha"][:7],x["commit"]["message"].splitlines()[0]) for x in L(r+"-commits.json") if T(x["commit"]["committer"]["date"])>now-dt.timedelta(7)])
    o=flat(r+"-open.json"); iss=[x for x in o if "pull_request" not in x]; pr=[x for x in o if "pull_request" in x]; m=now-dt.timedelta(30)
    print("open issues",len(iss),"open PRs",len(pr),"/",len(flat(r+"-pulls.json")),"| stale issues",sum(T(x["updated_at"])<m for x in iss),"stale PRs",sum(T(x["updated_at"])<m for x in pr))
    root="github/clone-"+r; files=g("ls-files").splitlines(); print("files",len(files),"by dir",Counter(os.path.dirname(f) for f in files if f.endswith(".py")).most_common(12)); print("root files",[f for f in files if "/" not in f],[f for f in files if f.startswith(".github")][:30])
    src={}
    for f in files:
        if f.endswith(".py"):
            src[f]=open(root+"/"+f,encoding="utf8").read()
    print("long",sorted([(s.count("\n"),f) for f,s in src.items() if s.count("\n")>=590],reverse=True))
    td=[(f,i,l.strip()[:120]) for f in files if not re.search(r"\.(png|gif|ico|lock|svg|pem|jpg)$",f) and os.path.isfile(root+"/"+f) for i,l in enumerate(open(root+"/"+f,encoding="utf8",errors="ignore").read().splitlines(),1) if re.search(r"\b(TODO|FIXME|XXX|HACK)\b",l)]
    print("todo",len(td)); [print("   ",*x) for x in td]
    imp={}
    for f in src:
        pkg=re.sub("^src/","",f)[:-3].split("/"); base=pkg[:-1]
        try: tree=ast.parse(src[f])
        except SyntaxError: print("syntax",f); continue
        for n in ast.walk(tree):
            q=[]
            if isinstance(n,ast.ImportFrom):
                b=base[:len(base)-n.level+1] if n.level else []; mod=b+(n.module.split(".") if n.module else []); q=[mod]+[mod+[a.name] for a in n.names]
            elif isinstance(n,ast.Import): q=[a.name.split(".") for a in n.names]
            for t in q: imp.setdefault("/".join(t),set()).add(f)
    mods={re.sub("^src/","",f)[:-3].removesuffix("/__init__") for f in src}
    print("imported by",[(k,len(v),sum("test" not in x for x in v)) for k,v in sorted(imp.items(),key=lambda x:-len(x[1])) if k in mods][:14])
print()
for r in("requests","httpie","demo"):
    rec=L(r+"-recent.json"); w=now-dt.timedelta(8)
    for x in rec:
        for d in("created_at","closed_at"):
            if x[d] and T(x[d])>w: print(r,"PR" if "pull_request" in x else "issue",x["number"],d,x[d],x["state"],x.get("state_reason"),(x.get("pull_request") or {}).get("merged_at"),x["title"][:90])
