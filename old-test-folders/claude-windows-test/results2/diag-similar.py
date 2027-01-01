# On a COPY of the database: what "similar reports exist" refers to for two issues.
import os,sys
os.environ["DATABASE_URL"]="sqlite:///"+sys.argv[1]; os.environ["BACKGROUND_JOBS_ENABLED"]="false"; sys.path.insert(0,sys.argv[2])
from app.db.session import SessionLocal
from app.db.models import Issue
from app.services import issue_analysis as ia
db=SessionLocal(); seen={}; orig=ia.symptoms
ia.symptoms=lambda i: seen.setdefault(i.id,orig(i)) if i.id not in seen else seen[i.id]
from app.services import triage
r=triage._compute(db,1)
for v in r.values():
    if v.number in(6245,7653,7443): print(v.number,[(c["github_issue_number"],c["title"][:75],c["final_duplicate_score"]) for c in v.duplicates["duplicate_candidates"] if c["duplicate_state"]!="UNLIKELY_DUPLICATE"])
