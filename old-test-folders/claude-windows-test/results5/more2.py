import json,re,glob,subprocess,os,posixpath
L=lambda n:json.load(open("github/"+n,encoding="utf8")); J=lambda f:json.load(open(f,encoding="utf8"))
n=lambda s:re.sub(r"\W+","",s)
for r,q in(("express","10"),("httpie","10")):
    for i,f in enumerate(J(f"raw-{r}-q{q}.json")["verified_facts"],1):
        m=re.match(r"(\S+) lines (\d+)-(\d+): (.*)$",f["text"],re.S); t=open(f"github/clone-{r}/"+m[1],encoding="utf8").read().split("\n"); print(r,i,m[1],m[2],m[3],"quote in range",n(m[4]) in n("\n".join(t[int(m[2])-1:int(m[3])])),"file has",len(t))
for r,f in(("express","Readme.md"),("httpie","README.md")):
    q=re.search('says: "(.*)"$',J(f"raw-{r}-q08.json")["verified_facts"][1]["text"])[1]; k=lambda s:re.sub(r"\W+|_","",re.sub(r"\]\([^)]*\)|\]\[[^\]]*\]","]",s)); print("README",r,k(q) in k(open(f"github/clone-{r}/{f}",encoding="utf8").read()))
T={}
for r in("express","httpie","demo"):
    for p in L(r+"-open.json"):
        for x in p: T[(r,x["number"])]=x["title"]
    for x in L(r+"-recent.json"): T.setdefault((r,x["number"]),x["title"])
for f in sorted(glob.glob("raw-*.json")):
    r=f.split("-")[1]; a=J(f)
    for s in a["verified_facts"]+a["interpretations"]:
        m=re.match(r'(?:Issue|PR) #(\d+) "(.*)" (?:is|has|seems|says|needs|carries|\()',s["text"]) or re.match(r'(?:Merged|Closed|Opened) #(\d+): (.*) \([^)]*\)\.',s["text"])
        if m and T.get((r,int(m[1])),"?").strip()!=m[2].strip(): print("TITLE DIFF",f,s["text"][:140],"| GitHub:",T.get((r,int(m[1]))))
# JS import graph of express
root="github/clone-express"; fs=subprocess.run(["git","-C",root,"ls-files"],capture_output=True,text=True).stdout.split(); js=[f for f in fs if re.search(r"\.(js|ts|mjs|cjs)$",f)]; S=set(fs); imp={}
for f in js:
    for m in re.finditer(r"require\(\s*['\"](\.[^'\"]*)['\"]\s*\)",open(root+"/"+f,encoding="utf8").read()):
        p=posixpath.normpath(posixpath.join(posixpath.dirname(f),m[1])); p="" if p=="." else p
        for c in(p,p+".js",p+".json",posixpath.join(p,"index.js")):
            if c in S: imp.setdefault(c,set()).add(f); break
print("js files",len(js)); print([(k,len(v)) for k,v in sorted(imp.items(),key=lambda x:-len(x[1]))[:12]])
from collections import Counter
print(Counter(posixpath.dirname(f) or "(root)" for f in js).most_common(8), Counter("/".join(f.split("/")[:1]) for f in js))
print("lib importers",{k:sorted(v) for k,v in imp.items() if k.startswith("lib/")})
for pr in(3730,7551,7550):
    ch={y["filename"] for p in L(f"det/express-pr-{pr}-files.json") for y in p}; code={c for c in ch if c.endswith(".js") and "test/" not in c}
    print(pr,"importers",sorted({s for k in code for s in imp.get(k,())}-ch))
