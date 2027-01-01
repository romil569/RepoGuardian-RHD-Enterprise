import json,re,sys,os,ast
sys.path.insert(0,".")
L=lambda n:json.load(open("github/"+n,encoding="utf8"))
AREAS=(("auth",r"\bauth\w*|\blogin\b|\bpermission|\boauth\b"),("security",r"\bsecurity\b|\bencrypt|\bsecrets?\b"),("CI",r"\bdeploy|\bci\b|\bdocker"),("dep",r"\bdependenc|\bbump\b|\bupgrade"),("mig",r"\bmigrat|\bschema\b"))
for n in(1494,1971,1968,1959,1908,2022):
    x=L(f"det/httpie-pr-{n}.json"); t=x["title"]+"\n"+(x["body"] or "")
    print("\nPR",n,"body",len(t),"updated",x["updated_at"]); 
    for a,p in AREAS:
        m=[re.sub(r"\s+"," ",t[max(0,k.start()-50):k.end()+50]) for k in re.finditer(p,t,re.I)]
        if m: print("  ",a,len(m),m[:3])
    if n!=1494: print(re.sub(r"\n+","\n",t)[:1100])
pr=[x for p in L("httpie-pulls.json") for x in p]; pr.sort(key=lambda x:x["updated_at"],reverse=True); print("\n25 newest updated:",[x["number"] for x in pr[:25]])
a=json.load(open("raw-httpie-q11.json",encoding="utf8"))
src={s["id"]:s for s in a["sources"]}
for h in a["hypotheses"]: print(h["text"][:60],[(src[i]["source_type"],src[i].get("github_number"),src[i]["title"],src[i]["source_url"]) for i in h["sources"]])
a=json.load(open("raw-demo-q10.json",encoding="utf8")); src={s["id"]:s for s in a["sources"]}
for h in a["hypotheses"]: print(h["text"][:60],[(src[i]["source_type"],src[i].get("github_number"),src[i]["title"]) for i in h["sources"]])
def imps(r):
    root="github/clone-"+r; out={}
    import subprocess
    for f in subprocess.run(["git","-C",root,"ls-files","*.py"],capture_output=True,text=True).stdout.splitlines():
        base=re.sub("^src/","",f)[:-3].split("/")[:-1]; q=set()
        for n in ast.walk(ast.parse(open(root+"/"+f,encoding="utf8").read())):
            if isinstance(n,ast.ImportFrom):
                b=base[:len(base)-n.level+1] if n.level else []; mod=b+(n.module.split(".") if n.module else []); q|={"/".join(mod)}|{"/".join(mod+[z.name]) for z in n.names}
            elif isinstance(n,ast.Import): q|={z.name.replace(".","/") for z in n.names}
        out[f]=q
    return out
import warnings; warnings.simplefilter("ignore")
for r,sets in(("requests",[["auth"],["adapters","models"],["models"],["cookies"]]),("httpie",[["sessions"]]),("demo",[["auth"],["uploads"]])):
    I=imps(r); pk={"requests":"requests/","httpie":"httpie/","demo":"repoguardian_demo/"}[r]
    for s in sets: print(r,s,sorted(f for f,q in I.items() if any(pk+k in q for k in s) and re.sub("^src/","",f)[:-3] not in [pk+k for k in s]))
    if r=="httpie":
        grp=lambda m: "httpie" if m.count("/")<=1 else "/".join(m.split("/")[:2])
        files={re.sub(r"(/__init__)?\.py$","",f):f for f in I}
        E={}
        for f,q in I.items():
            if f.startswith("httpie/"):
                for t in q:
                    if t in files and files[t].startswith("httpie/") and grp(files[t])!=grp(f): E.setdefault((grp(f),grp(files[t])),[]).append((f,t))
        for (x,y),v in sorted(E.items()):
            if (y,x) in E and x<y: print("cycle",x,y,v[:2],E[(y,x)][:2])
