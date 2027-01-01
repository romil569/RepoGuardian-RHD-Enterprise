# Prints results per model, or the compact log of one bug: python -I extract.py [model ID]
import json,re,sys
from pathlib import Path
R=Path("practice1")
if len(sys.argv)>2:
    m,b=sys.argv[1:3]; on=False
    for l in (R/f"practice-{m}-fast"/"log.txt").read_text(encoding="utf-8").splitlines():
        if f"--- {b}:" in l: on=True
        if on:
            if l.startswith("<<< "):
                h,_,j=l.partition(") "); print(h+")")
                for k,v in json.loads(j).items():
                    if k=="edits":
                        for e in v: print("  edit",e["path"],"\n    -",e["old"].replace("\n","\n    - "),"\n    +",e["new"].replace("\n","\n    + "))
                    elif k=="test_code": print("  test_code:\n    "+v.strip().replace("\n","\n    "))
                    else: print(f"  {k}: {v}")
            elif l.startswith("!!!") or re.match(r"\[ *[\d.]+s\] (rejected|step|---|===)",l): print(l[:600])
            elif re.match(r"\[ *[\d.]+s\] failed",l): print(l[:30],"FAILED:",*[x for x in l.replace("\\n","\n").splitlines() if x.startswith(("E ","HDR STOPPED"))][:8],sep="\n    ")
            elif l.startswith(("The test does not","The test fails because","The test was not","The edit was not","test: ","fix: ")): print("  told model:",l[:400])
        if on and f"=== {b}:" in l: break
else:
    for d in sorted(R.iterdir()):
        f=d/"results.json"
        if not f.exists(): print(d.name,"no result yet"); continue
        r=json.loads(f.read_text(encoding="utf-8")); print("\n##",d.name,r["correct"],"/",r["of"],r["speed"],"| gpu",r["gpu"]["used_mb"],"MB | main untouched",r["main_untouched"],"| min",r["minutes"],"| calls",r["stats"].get("calls"))
        for x in r["rows"]: print(x["id"],x["status"],x["correct"],x["seconds"],"|",x["category"],f'{x["file"]}:{x["line"]}',x["reason"][:170],"| WHY",x.get("why","")[:200].replace("\n"," ") if not x["correct"] else "")
