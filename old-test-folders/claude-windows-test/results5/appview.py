# Read-only look at the app's own numbers, on a temporary copy of its database.
import sys; sys.path.insert(0,sys.argv[1])
from app.db.session import SessionLocal
from app.services.triage import *
from app.services.pr_intelligence import open_pr_risks
db=SessionLocal()
for rid,n in((1,"express"),(2,"demo"),(3,"httpie")):
    c=duplicate_clusters(db,rid,1000); print(n,"groups without the limit of 8:",len(c),[[(m["number"],m["state"]) for m in x["members"]] for x in c])
    t=open_triage(db,rid); print("  needs info",[i.number for i in t if i.decision=="NEEDS_INFORMATION"]); by={i.number:i for i in t}
    for k in {"express":(7560,6711,7510,7538,2896,7660),"httpie":(1202,1622,1640,1632),"demo":(8,10)}[n]: print("  ",k,by[k].category,by[k].release["regression_state"],[(d["github_issue_number"],d["final_duplicate_score"],d["title"][:60]) for d in by[k].duplicates["duplicate_candidates"][:4]])
    r=open_pr_risks(db,rid); print("  read files:",[(x["github_pr_number"],x["risk_score"]) for x in r if x["basis"]!="wording_only"][:6],"count",sum(x["basis"]!="wording_only" for x in r))
