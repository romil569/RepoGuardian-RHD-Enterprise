from lab import *
e,f=load('celery');I={i['number']:i for i in e['issues']}
ns=sorted({n for p in f['duplicate_pairs'] for n in p['issues']})
import re
for n in ns:
  t=re.sub(r'\*\*[^*]{0,60}\*\*:?',' ',body(I[n],99999)); 
  # skip the template head
  k=max(t.find('Steps to Reproduce'),t.find('None'),0)
  print('=====',n,I[n]['title'],'\n   ',t[k:k+1500])
