import json,sys,glob
for f in sys.argv[1:]:
    a=json.load(open(f,encoding="utf8")); src={s["id"]:s for s in a.get("sources",[])}
    print("\n#####",f,a["question"],"|",a["intent"],"|",a["confidence"]); print("ANSWER:",a["answer"])
    for b in("verified_facts","interpretations","hypotheses"):
        for x in a[b]: print(f" [{b[:4]}]",x["text"][:700].replace("\n"," / "),"<<",[ (src[i].get("source_url") or src[i].get("title")) for i in x["sources"]])
    print(" unknowns:",a["unknowns"]); print(" actions:",a["recommended_actions"]); print(" trace:",[t["summary"] for t in a["trace"]])
