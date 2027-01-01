import json,glob,re,sys
for f in sorted(glob.glob("raw-*.json")):
    if len(sys.argv)>1 and sys.argv[1] not in f: continue
    a=json.load(open(f,encoding="utf8")); print("\n##",f[4:-5],a["question"]); print("HEAD",a["answer"])
    for k,n in(("V","verified_facts"),("I","interpretations"),("H","hypotheses")):
        for i,s in enumerate(a[n],1): print(k+str(i),s["text"])
    print("   unknowns:",a.get("unknowns"))
