import sys,io,tarfile,time,json,sqlite3
sys.path.insert(0,'.')
from collections import Counter
from urllib.request import Request
from app.github import client as C
from app.services import source_analysis as S
from app.core.config import settings
g=C.github_service(); print('service',type(g).__name__)
ref='c184a0aa7339f34552864ca8adcd1b9b5191e9ea'; full='psf/requests'
t=time.time(); a=g.get_archive(full,ref,settings.max_archive_bytes); print('get_archive ->',None if a is None else len(a),'bytes',round(time.time()-t,1),'s')
if a is None:
    r=Request(f"{g.api_base.rstrip('/')}{g._repo_path(full)}/tarball/{ref}",headers=g._headers())
    try:
        with C._archive_opener.open(r,timeout=60) as x: d=x.read(settings.max_archive_bytes+1); print('direct ok, bytes',len(d),'limit',settings.max_archive_bytes)
    except Exception as e: print('ERROR',type(e).__name__,str(e)[:300],'| cause',repr(getattr(e,'reason',None))[:300])
tree=g.get_tree(full,'main'); blobs=[e for e in tree['entries'] if e.get('type')=='blob']
cand=sorted((str(e['path']) for e in blobs if S._wanted(e)),key=S._rank); print('eligible',len(cand))
if a:
    try:
        with tarfile.open(fileobj=io.BytesIO(a),mode='r|gz') as tar: print('tar members',sum(1 for _ in tar))
    except Exception as e: print('TAR ERROR',type(e).__name__,e)
texts=S.read_sources(g,full,ref,cand[:settings.max_source_files_read]); print('files read now',len(texts))
p=S.build_profile(blobs,texts); print('modules',[(m['id'],m['files']) for m in p['modules']]); print('edges',[(e['source'],e['target'],e['imports']) for e in p['edges']]); print('largest',p['largest_files'][:3])
