# Read-only look at which issues the app itself compared (uses app3's own code and database).
import sys; sys.path.insert(0,"."); 
from app.db.session import SessionLocal; from app.db.models import Issue
from app.services.issue_analysis import *
db=SessionLocal(); rel=db.query(Release).filter_by(repository_id=1).all()
for n in(6245,7443,7653,7649):
    i=db.query(Issue).filter_by(repository_id=1,github_issue_number=n).one(); print("\n",n,i.title); [print("   ",c["github_issue_number"],c["state"],c["final_duplicate_score"],c["title"][:95],"|",c["why_similar"][:110]) for c in analyze_duplicates(db,i,4)["duplicate_candidates"]]
print("\nopen issues whose own text names a requests release and a working older one / regression words:")
for i in db.query(Issue).filter_by(repository_id=1,state="OPEN"):
    t=f"{i.title}\n{i.body or ''}"
    m=re.search(r"(?i)works? (?:fine |well |ok )?(?:on|in|with|under) (?:requests )?v?2\.\d+|worked (?:on|in|with) (?:requests )?v?2\.\d+|absent on|regression|since (?:requests )?v?2\.\d+|breaking change|(?:after|when) upgrad\w+|used to work|2\.34\.0",t)
    if m: print("  ",i.github_issue_number,mentions_release(i,rel),classify_issue(i)["category"],i.title[:80],"|",re.sub(r"\s+"," ",t[max(0,m.start()-60):m.end()+50]))
