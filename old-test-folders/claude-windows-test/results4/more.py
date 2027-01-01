import json,re,glob,subprocess
L=lambda n:json.load(open("github/"+n,encoding="utf8"))
for r,n in(("httpie",1202),("httpie",1622),("httpie",1640),("requests",7651)): print(r,n,[(y["created_at"][:10],y["user"]["login"]) for p in L(f"det/{r}-{n}-c.json") for y in p])
print("1812 CVE:",[re.sub(r"\s+"," ",L("det/httpie-1812.json")["body"][max(0,m.start()-80):m.end()+40]) for m in re.finditer("CVE-",L("det/httpie-1812.json")["body"])])
# file quotes
for r in("requests","httpie"):
    a=json.load(open(f"raw-{r}-q10.json",encoding="utf8"))
    for i,f in enumerate(a["verified_facts"],1):
        m=re.match(r"(\S+) lines (\d+)-(\d+): (.*)$",f["text"],re.S); t=open(f"github/clone-{r}/"+m[1],encoding="utf8").read().split("\n"); n=lambda s:re.sub(r"\W+","",s); print(r,i,m[1],m[2],m[3],"quote in range",n(m[4]) in n("\n".join(t[int(m[2])-1:int(m[3])])),"file has",len(t))
    a=json.load(open(f"raw-{r}-q08.json",encoding="utf8")); q=re.search('says: "(.*)"',a["verified_facts"][1]["text"])[1]; rd=open(f"github/clone-{r}/README.md",encoding="utf8").read(); n=lambda s:re.sub(r"\W+|_","",re.sub(r"\]\([^)]*\)","]",s)); print("README",n(q) in n(rd))
print(subprocess.run("grep -n 'def \\(resolve_redirects\\|get_redirect_target\\|should_strip_auth\\)' github/clone-requests/src/requests/sessions.py; git -C github/clone-httpie ls-files extras | grep -E '\\.(py|rb|sh|js)$'; git -C github/clone-requests ls-files tests/certs | grep -E 'key|pem'; git -C github/clone-httpie ls-files | grep -E '\\.(pem|key)$|Dockerfile'; git -C github/clone-httpie log -4 --format='%h %cI %s' 3.2.0; grep -n -i -A14 'install_requires\\|project.dependencies\\|^dependencies' github/clone-requests/pyproject.toml; cat github/clone-requests/requirements-dev.txt; grep -n -A30 install_requires github/clone-httpie/setup.cfg github/clone-httpie/setup.py | head -40",shell=True,executable=r"C:\Program Files\Git\bin\bash.exe",capture_output=True,text=True).stdout)
T={}
for r in("requests","httpie","demo"):
    for f in(r+"-open.json",):
        for p in L(f):
            for x in p: T[(r,x["number"])]=x["title"]
    for x in L(r+"-recent.json"): T.setdefault((r,x["number"]),x["title"])
for f in glob.glob("raw-*.json"):
    r=f.split("-")[1]; a=json.load(open(f,encoding="utf8"))
    for s in a["verified_facts"]+a["interpretations"]:
        m=re.match(r'(?:Issue|PR) #(\d+) "(.*)" (?:is|has|seems|says|needs|\()',s["text"]) or re.match(r'(?:Merged|Closed|Opened) #(\d+): (.*) \([^)]*\)\.',s["text"])
        if m and T.get((r,int(m[1])),"?").strip()!=m[2].strip(): print("TITLE DIFF",f,s["text"][:120],T.get((r,int(m[1]))))
# wider regression look, bug-labelled httpie issues
for p in L("httpie-open.json"):
    for x in p:
        if "pull_request" in x: continue
        t=x["title"]+"\n"+(x["body"] or "")
        for m in re.finditer(r"any ?more|\brecent(?:ly)?\b|\bworked\b|\bbroke\w*|\bupgrad\w+|\bupdat(?:ed|ing) (?:to|http|from|my|the)|\bsince\b|previous\w*|\bolder version|\bnewer version|\bbefore (?:version|v?\d)|\bused to\b|no longer|latest version of (?!HTTPie\.)|regress",t,re.I): print("#%d"%x["number"],x["title"][:60],"|",re.sub(r"\s+"," ",t[max(0,m.start()-60):m.end()+60]))
