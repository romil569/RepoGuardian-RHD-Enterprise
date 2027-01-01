# Proof only: patches the running process, not the app's files. Read-only GitHub requests.
import sys,time; sys.path.insert(0,'.')
from urllib.request import Request,build_opener
from urllib.error import HTTPError
from app.github import client as C
from app.services import source_analysis as S
from app.core.config import settings
g=C.github_service(); full='psf/requests'; ref='c184a0aa7339f34552864ca8adcd1b9b5191e9ea'
seen=[]
orig=C._ArchiveRedirect.redirect_request
def spy(self,req,fp,code,msg,headers,newurl):
    r=orig(self,req,fp,code,msg,headers,newurl); seen.append((C.urlparse(newurl).hostname,sorted(k for k in r.headers),r.headers.get('Host'))); return r
C._ArchiveRedirect.redirect_request=spy
print('1 as shipped: archive', g.get_archive(full,ref,settings.max_archive_bytes) is not None,'| redirected to',seen)
def fixed(self,req,fp,code,msg,headers,newurl):
    r=orig(self,req,fp,code,msg,headers,newurl); r.headers.pop('Host',None); return r
C._ArchiveRedirect.redirect_request=fixed
t=time.time(); a=g.get_archive(full,ref,settings.max_archive_bytes); print('2 without old Host header: archive bytes',a and len(a),round(time.time()-t,1),'s')
tree=g.get_tree(full,'main'); blobs=[e for e in tree['entries'] if e.get('type')=='blob']; cand=sorted((str(e['path']) for e in blobs if S._wanted(e)),key=S._rank)
texts=S.read_sources(g,full,ref,cand[:settings.max_source_files_read]); p=S.build_profile(blobs,texts)
print('  files read',len(texts),'of',len(cand)); print('  edges',[(e['source'],e['target'],e['imports']) for e in p['edges']])
print('  missing before fix, src only:',[x for x in cand if x.startswith('src/') and x not in cand[:40]])
for name,f in (('issues',g.get_repository_issues),('pulls',g.get_pull_requests)):
    t=time.time(); rows=f(full,state='open',limit=1000); print('3 state=open',name,len(rows),round(time.time()-t,1),'s')
