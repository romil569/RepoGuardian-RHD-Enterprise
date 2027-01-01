import json,sys
from pathlib import Path
for d in sorted(Path(sys.argv[1]).iterdir()):
    f=d/"results.json"
    if not f.exists(): print(d.name,"no results yet"); continue
    r=json.loads(f.read_text(encoding="utf-8"))
    print("##",d.name,r["correct"],"/",r["of"],r["minutes"],"min main_untouched",r["main_untouched"]); print(r["speed"])
    for x in r["rows"]:
        print("-",x["id"],"|",x["what"],"|",x["status"],"| correct",x["correct"],"| doubt",x.get("doubted"),"| plan",x["plan_seconds"],"fix",x.get("fix_seconds"),"total",x["seconds"],"| attempts",x.get("attempts"))
        if not x["correct"]:
            print("   why:",x["category"],x["reason"][:300],"//",x.get("why"))
            if x.get("diff"): print(x["diff"])
