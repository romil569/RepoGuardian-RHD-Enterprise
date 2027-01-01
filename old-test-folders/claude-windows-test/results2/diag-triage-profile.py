# Samples the stack of triage_repository on a COPY of the app database (path in argv[1]).
import os,sys,time,threading,traceback,collections
os.environ["DATABASE_URL"]="sqlite:///"+sys.argv[1].replace("\\","/"); os.environ["BACKGROUND_JOBS_ENABLED"]="false"
sys.path.insert(0,sys.argv[2])
from app.db.session import SessionLocal
from app.db.models import Issue,PullRequest,Release
from app.services import triage
db=SessionLocal(); print("issues",db.query(Issue).count(),"prs",db.query(PullRequest).count(),"releases",db.query(Release).count(),flush=True)
main=threading.main_thread().ident; hits=collections.Counter(); lines=collections.Counter(); t0=time.time(); done=False
def sample():
    while not done:
        f=sys._current_frames().get(main); names=[]
        for fr,ln in traceback.walk_stack(f):
            fn=fr.f_code.co_filename.replace("\\","/")
            if "/app/" in fn and ".venv" not in fn: names.append((fn.split("/app/")[-1],fr.f_code.co_name,ln))
        if names: lines[names[0]]+=1
        for n in {(a,b) for a,b,_ in names}: hits[n]+=1
        if time.time()-t0>45: report("STOPPED at 45s, not finished"); os._exit(0)
        time.sleep(0.05)
def report(s):
    print(s,f"{time.time()-t0:.1f}s"); tot=sum(lines.values()) or 1
    print("inclusive:"); [print(f"  {100*c//tot:3d}%",*k) for k,c in hits.most_common(12)]
    print("innermost line:"); [print(f"  {100*c//tot:3d}%",*k) for k,c in lines.most_common(8)]; sys.stdout.flush()
threading.Thread(target=sample,daemon=True).start()
triage.triage_repository(db,1); done=True; report("FINISHED")
