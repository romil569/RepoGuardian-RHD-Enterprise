# Times triage on a COPY of the database: once as shipped (2 minute cap by caller), once with symptoms() remembered per issue.
import os,sys,time
os.environ["DATABASE_URL"]="sqlite:///"+sys.argv[1]; os.environ["BACKGROUND_JOBS_ENABLED"]="false"; sys.path.insert(0,sys.argv[2])
from app.db.session import SessionLocal
from app.services import triage, issue_analysis as ia
db=SessionLocal(); calls=[0]; orig=ia.symptoms
if sys.argv[3]=="memo":
    seen={}
    def once(issue):
        if issue.id not in seen: calls[0]+=1; seen[issue.id]=orig(issue)
        return seen[issue.id]
    ia.symptoms=once
else:
    def counted(issue): calls[0]+=1; return orig(issue)
    ia.symptoms=counted
t=time.time(); r=triage._compute(db,1); d=time.time()-t
print(sys.argv[3],f"{d:.1f}s for {len(r)} issues, symptoms() ran {calls[0]} times",flush=True)
import hashlib,json; print("  result hash",hashlib.sha256(json.dumps([(k,v.priority,v.duplicates) for k,v in sorted(r.items())],default=str,sort_keys=True).encode()).hexdigest()[:16])
