import json,re,glob
for i,f in enumerate(json.load(open("raw-requests-q09.json",encoding="utf8"))["verified_facts"],1):
    m=re.match(r"(\S+) lines (\d+)-(\d+): (.*)$",f["text"],re.S); L=open("github/clone-requests/"+m[1],encoding="utf8").read().split("\n")[int(m[2])-1:int(m[3])]
    n=lambda s:re.sub(r"\W+","",s); print(i,m[1],m[2],m[3],n(m[4]) in n("\n".join(L)), "file lines",len(open("github/clone-requests/"+m[1],encoding="utf8").read().split("\n")))
rd=open("github/clone-requests/README.md",encoding="utf8").read(); q=re.search('says: "(.*)"',json.load(open("raw-requests-q08.json",encoding="utf8"))["verified_facts"][1]["text"])[1]; print("README quote",re.sub(r"\W+","",q) in re.sub(r"\W+","",rd))
T={}
for f in("requests-open","requests-issues-all-recent"):
    d=json.load(open(f"github/{f}.json",encoding="utf8")); d=[x for p in d for x in p] if isinstance(d[0],list) else d
    for x in d: T[x["number"]]=x
TD={x["number"]:x for p in json.load(open("github/demo-open.json",encoding="utf8")) for x in p}
bad=ok=0
for f in sorted(glob.glob("raw-*.json")):
    a=json.load(open(f,encoding="utf8")); t=TD if "demo" in f else T
    for s in a["verified_facts"]+a["interpretations"]:
        m=re.match(r'(?:Issue|PR) #(\d+) "(.*)" (?:is|has|does|needs|says|\()',s["text"]) or re.match(r'(?:Merged|Closed|Opened) #(\d+): (.*) \((.*?)\)\.',s["text"])
        if m:
            x=t[int(m[1])]; good=m[2].strip()==x["title"].strip(); ok+=good; bad+=not good
            if not good: print("TITLE",f,m[0][:140],"<>",x["title"])
            if s["text"][:6] in("Merged","Closed","Opened"): print("  ",s["text"][:14],m[3],"created",x["created_at"],"closed",x["closed_at"])
print("titles ok",ok,"bad",bad)
print("demo closed",[x["number"] for x in json.load(open("github/demo-issues-all-recent.json",encoding="utf8")) if x["state"]!="open"],[(n,x["created_at"]) for n,x in TD.items() if n in(8,10,11)]); [print(TD[n]["title"],"|",TD[n]["body"]) for n in(9,10,11)]
