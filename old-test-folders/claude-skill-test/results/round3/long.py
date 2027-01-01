from j import *
import subprocess
from concurrent.futures import ThreadPoolExecutor
red=c.Redactor()
def g(p): return json.loads(subprocess.run(['gh','api',p],capture_output=True,check=True).stdout.decode('utf-8'))
for o,r in(('black','psf/black'),('scrapy','scrapy/scrapy')):
  e,f=load(o);I={i['number']:i for i in e['issues']};raw={}
  for pg in ThreadPoolExecutor(6).map(lambda p:g(f'repos/{r}/issues?state=open&per_page=100&page={p}'),range(1,5)):
    for i in pg: raw[i['number']]=i['body'] or ''
  rest=[n for n in I if n not in raw]
  for n,i in zip(rest,ThreadPoolExecutor(6).map(lambda n:g(f'repos/{r}/issues/{n}'),rest)): raw[n]=i['body'] or ''
  tr=[n for n in I if I[n]['body'].endswith('[truncated]')]
  longs=sorted((n for n in I if len(raw[n])>c.BODY_CHARS),key=lambda n:-len(raw[n]))
  print('####',o,'issues',len(I),'raw >6000:',len(longs),'| still [truncated]:',len(tr),tr,'| raw >4000 (old limit):',sum(len(raw[n])>4000 for n in I))
  norm=lambda t:[x.strip() for x in t.replace('\r','').split('\n') if x.strip()]
  for n in longs:
    full=red.clean(raw[n],'x');st=I[n]['body'].replace('\n[truncated]','');kept=set(norm(st))
    F=norm(full)
    lost=[]
    # lines before the cut that are absent from the stored text
    last=max([k for k,x in enumerate(F) if x in kept] or [0])
    lost=[x for x in F[:last+1] if x not in kept]
    print(n,'raw',len(raw[n]),'stored',len(st),'cut' if n in tr else 'whole','| lines removed before the cut:',len(lost))
    for x in lost[:14]: print('      -',x[:110].replace('://','[:]//'))
print('mode','3745 raw length',len(g('repos/scrapy/scrapy/issues/3745')['body'] or ''))
