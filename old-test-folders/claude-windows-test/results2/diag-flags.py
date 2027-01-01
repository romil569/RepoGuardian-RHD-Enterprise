import os,sys,re
os.environ["DATABASE_URL"]="sqlite:///"+sys.argv[1]; os.environ["BACKGROUND_JOBS_ENABLED"]="false"; sys.path.insert(0,sys.argv[2])
from app.db.session import SessionLocal
from app.db.models import Issue
from app.services import issue_analysis as ia
import inspect
db=SessionLocal(); g=lambda n:db.query(Issue).filter_by(repository_id=1,github_issue_number=n).one()
for n in(7638,4486,5021,5411,5746): print("SEC",n,{k:v for k,v in ia.analyze_security(g(n)).items() if k!="explanation"})
pats=[(k,v) for k,v in vars(ia).items() if isinstance(v,re.Pattern)]
import json
reg=[4325,4425,4842,4965,5263,5411,6008,6015,6086,6167,6245,6734,7122,7443,7617,7638,7652,7653,7658]
R=[(k,v) for k,v in pats if re.search("RELEASE|UPGRADE|REGRESS|VERSION",k)]
print("release patterns",[k for k,_ in R])
for n in reg:
    i=g(n); t=f"{i.title}\n{i.body or ''}"; print("REL",n,i.title[:60],"|",[t[max(0,m.start()-45):m.end()+45].replace("\n"," ").replace("\r","") for k,p in R for m in list(p.finditer(t))[:2]] if R else "")
for i in db.query(Issue).filter_by(repository_id=1,state="OPEN"):
    if re.search(r"\bCVE-|vulnerab|\bsecurity (?:issue|risk|bug|problem|hole|fix)|leak(?:s|ed)? (?:cred|auth|pass|tok)",f"{i.title}\n{i.body or ''}",re.I): 
        t=f"{i.title}\n{i.body or ''}"; m=re.search(r"\bCVE-|vulnerab|\bsecurity (?:issue|risk|bug|problem|hole|fix)|leak(?:s|ed)? (?:cred|auth|pass|tok)",t,re.I); print("OPEN+SECWORD",i.github_issue_number,i.title[:70],"|",t[max(0,m.start()-60):m.end()+60].replace("\n"," "))
