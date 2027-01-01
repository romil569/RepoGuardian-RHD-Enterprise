import json,urllib.request,urllib.error,time,re
B="http://127.0.0.1:8000"
def call(p,d=None):
    r=urllib.request.Request(B+p,json.dumps(d).encode() if d else None,{"Content-Type":"application/json"})
    for i in range(6):
        try: return json.load(urllib.request.urlopen(r,timeout=300))
        except urllib.error.HTTPError as e:
            if e.code!=429: raise
            print("   429, waiting"); time.sleep(20)
C=["Is it ready for a release?","Which open pull requests are riskiest?","Which issues are security-related?","What should be cleaned up?","What are the most important issues?","Which issues are duplicates?","Which issues need more information?","What does this project do?"]
Q={"psf/requests":C+["Give me a weekly brief","Which file handles redirects?","What broke after 2.34.0?"],"httpie/cli":C+["Give me a weekly brief","Which file handles sessions?","What broke after 3.2.0?"],"romil569/RepoGuardian-Demo":C+["Give me a weekly brief","What broke after v1.2.0?"]}
R=call("/api/repositories"); R=R if isinstance(R,list) else R.get("items") or R["repositories"]
ids={r["full_name"]:r["id"] for r in R}
for name,qs in Q.items():
    tag="requests" if "psf" in name else "httpie" if "httpie" in name else "demo"
    for i,q in enumerate(qs,1):
        t=time.time(); a=call("/api/rhd/query",{"repository_id":ids[name],"question":q}); s=time.time()-t
        json.dump(a,open(f"raw-{tag}-q{i:02}.json","w",encoding="utf8"),indent=1,ensure_ascii=False)
        print(f"{tag} {i} {q} | {a['intent']} | {a['confidence']} | {s:.2f}s | facts {len(a['verified_facts'])} interp {len(a['interpretations'])} hyp {len(a['hypotheses'])}")
