import json,re,glob,os,ast,subprocess,datetime as dt
L=lambda n:json.load(open(n,encoding="utf8")); T=lambda s:dt.datetime.fromisoformat(s.replace("Z","+00:00"))
flat=lambda n:[x for p in L(n) for x in p]; now=T(open("fetched-at.txt").read().strip())
for r in("requests","demo"):
    print("\n=====",r); rp=L(r+"-repo.json"); print("description",repr(rp["description"]),"license",rp["license"],"lang",rp["language"])
    rel=flat(r+"-releases.json"); print("releases",[(x["tag_name"],x["published_at"],x["prerelease"]) for x in rel[:4]]); P=T(rel[0]["published_at"])
    c=L(r+"-commits.json"); print("commits after release by committer date",sum(T(x["commit"]["committer"]["date"])>P for x in c)," by author date",sum(T(x["commit"]["author"]["date"])>P for x in c),"| last 7d",sum(T(x["commit"]["committer"]["date"])>now-dt.timedelta(7) for x in c),"| newest",c[0]["commit"]["committer"]["date"])
    print("git: tag..HEAD",subprocess.run(["git","-C","clone-"+r,"rev-list","--count",rel[0]["tag_name"]+"..HEAD"],capture_output=True,text=True).stdout.strip(), "no-merges",subprocess.run(["git","-C","clone-"+r,"rev-list","--count","--no-merges",rel[0]["tag_name"]+"..HEAD"],capture_output=True,text=True).stdout.strip())
    o=flat(r+"-open.json"); iss=[x for x in o if "pull_request" not in x]; pr=[x for x in o if "pull_request" in x]; m=now-dt.timedelta(30)
    print("open issues",len(iss),"open PRs",len(pr),len(flat(r+"-pulls.json")),"| stale issues",sum(T(x["updated_at"])<m for x in iss),"stale PRs",sum(T(x["updated_at"])<m for x in pr))
    for k,l in(("issues",iss),("prs",pr)): print(" oldest",k,[(x["number"],x["updated_at"][:10]) for x in sorted(l,key=lambda x:x["updated_at"])[:6]])
    root="clone-"+r; files=[os.path.relpath(os.path.join(d,f),root).replace("\\","/") for d,_,fs in os.walk(root) if ".git" not in d.replace("\\","/").split("/") for f in fs]
    print("files",len(files),[f for f in files if not f.startswith(("docs/","tests/","src/"))]); print("ext",{e:sum(f.endswith(e) for f in files) for e in(".py",".js",".html",".css",".c",".sh")})
    py=[f for f in files if f.endswith(".py")]; src={f:open(root+"/"+f,encoding="utf8").read() for f in py}
    from collections import Counter; print("py per dir",Counter(os.path.dirname(f) for f in py))
    print("long",[(f,src[f].count("\n")) for f in py if src[f].count("\n")>=600])
    print("todo nontest"); [print("   ",f,i,l.strip()[:110]) for f in py if not f.startswith("tests") for i,l in enumerate(src[f].splitlines(),1) if re.search(r"#.*\b(TODO|FIXME|XXX|HACK)\b",l)]
    imp={}
    for f in py:
        pkg=re.sub("^src/","",f)[:-3].split("/"); base=pkg[:-1]
        for n in ast.walk(ast.parse(src[f])):
            T0=[]
            if isinstance(n,ast.ImportFrom):
                b=base[:len(base)-n.level+1] if n.level else []; mod=b+(n.module.split(".") if n.module else []); T0=[mod]+[mod+[a.name] for a in n.names]
            elif isinstance(n,ast.Import): T0=[a.name.split(".") for a in n.names]
            for t in T0: imp.setdefault("/".join(t),set()).add(f)
    print("imported by"); [print("  ",k,len(v),sorted(v)) for k,v in sorted(imp.items(),key=lambda x:-len(x[1])) if any(re.sub("^src/","",f)[:-3]==k or re.sub("^src/","",f)==k+"/__init__.py" for f in py)]
    for f in sorted(glob.glob(r+"-pr-*.json")): x=L(f); print(f,sum(a["additions"]+a["deletions"] for a in x),[(a["filename"],a["changes"]) for a in x])
P=T("2026-05-14T00:00:00Z"); rel=T(flat("requests-releases.json")[0]["published_at"]); mg=L("requests-merged.json"); w=now-dt.timedelta(7)
mm=[x for x in mg["items"] if T(x["pull_request"]["merged_at"])>rel]; print("\nmerged PRs after release",len(mm),"total",mg["total_count"]); print("merged 7d",[(x["number"],x["pull_request"]["merged_at"],x["title"]) for x in mm if T(x["pull_request"]["merged_at"])>w])
for k,d in(("created","created_at"),("closed","closed_at")): print(k,[(x["number"],x[d],x["title"][:80]) for x in L(f"requests-{k}.json")["items"] if "pull_request" not in x and T(x[d])>w-dt.timedelta(1)])
