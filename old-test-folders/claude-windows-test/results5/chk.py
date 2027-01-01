import json,re,glob,subprocess,os
L=lambda n:json.load(open("github/"+n,encoding="utf8"))
from collections import Counter
for r in("express","httpie","demo"):
    iss=[x for p in L(r+"-open.json") for x in p if "pull_request" not in x]
    print(r,"labels",Counter(l["name"] for x in iss for l in x["labels"]).most_common(45))
    for x in iss:
        for l in x["labels"]:
            if re.search("info|await|respon|repro|incomplete|question",l["name"],re.I): print("   ",x["number"],l["name"],x["title"][:80])
for f in sorted(glob.glob("github/det/*-pr-*-files.json")):
    r,n=re.search(r"(\w+)-pr-(\d+)",f).groups(); p=L(f"det/{r}-pr-{n}.json"); fs=[y for z in json.load(open(f,encoding="utf8")) for y in z]
    print("\nPR",r,n,p["title"],p["state"],"updated",p["updated_at"][:10],"changed_files",p["changed_files"],"+-",p["additions"],p["deletions"],p["additions"]+p["deletions"],"listed",len(fs),"first100 sum",sum(y["changes"] for y in fs[:100]),"base",p["base"]["ref"])
    if len(fs)<=16: print("   ",[(y["filename"],y["status"],y["changes"]) for y in fs])
    else: print("    top dirs",Counter("/".join(y["filename"].split("/")[:2]) if y["filename"].startswith(("examples","test","lib",".github")) else y["filename"] for y in fs).most_common(25)); print("    auth-ish",[(y["filename"],y["status"],y["changes"],y.get("previous_filename")) for y in fs if re.search(r"auth|login|session|permission",y["filename"])]); print("    wf/manifest",[y["filename"] for y in fs if re.search(r"^.github|package.json|\.ts$",y["filename"])],"removed",sum(y["status"]=="removed" for y in fs))
