from j import *
import subprocess
from concurrent.futures import ThreadPoolExecutor
def g(p): return json.loads(subprocess.run(['gh','api',p],capture_output=True,check=True).stdout.decode('utf-8'))
for o,r in(('black','psf/black'),('scrapy','scrapy/scrapy')):
  e,f=load(o);red=c.Redactor();raw={}
  for pg in ThreadPoolExecutor(4).map(lambda p:g(f'repos/{r}/issues?state=open&per_page=100&page={p}'),range(1,5)):
    for i in pg:
      if 'pull_request' not in i: raw[i['number']]=i['body'] or ''
  T=c.template_text(list(raw.values()));print('####',o,'open',len(raw),'template lines/comments found',len(T));[print('   T:',repr(x[:100])) for x in list(T)[:12]]
  I={i['number']:i for i in e['issues']}
  for n in I:
    if n not in raw: raw[n]=g(f'repos/{r}/issues/{n}')['body'] or ''
  same=diff=0;D=[]
  for n in I:
    want=red.clean(raw[n],'x')
    if len(want)<=c.BODY_CHARS:
      if want==I[n]['body']: same+=1
      else: diff+=1;D.append(n)
  print('bodies within the limit: identical to GitHub',same,'different',diff,D)
  for n in sorted(I,key=lambda n:-len(raw[n]))[:3]:
    full=red.clean(raw[n],'x');st=c.without_template(full,T)
    A=full.splitlines();B=st.splitlines();k=0;gone=[]
    for x in A:
      if k<len(B) and B[k]==x: k+=1
      elif x.strip(): gone.append(x)
    print(n,'raw',len(raw[n]),'after stripping',len(st),'stored equals',c.shorten(st,c.BODY_CHARS)==I[n]['body'],'removed non-empty lines',len(gone));[print('     gone:',x[:120]) for x in gone[:12]]
e,f=load('scrapy')
for p in e['pulls']:
  if p['number']==3627:
    for m in re.finditer(r'(?i)password\W+([a-z_]{18})',p['body'] or ''): print('3627 is a dummy word:',bool(re.fullmatch(r'(?:my|to|in|is|no|an|of|on|as|by)_(?:secret|random|server|remote|client|strong)_\w{8}',m.group(1))),'function/variable-like:',(p['body'][m.end():m.end()+1]))
