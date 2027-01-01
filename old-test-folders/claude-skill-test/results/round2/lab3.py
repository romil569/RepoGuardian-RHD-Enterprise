from lab import *
for o in('requests','pandas','click','celery'):
  e,f=load(o);P={p['number']:p for p in e['pulls']}
  print('#####',o)
  for p in f['pull_requests'][:10]:
    d=P[p['number']]['detail']
    if not d: print(p['number'],'no detail',p['reasons']);continue
    mine={x['path'] for x in d['files']}
    print('==',p['number'],p['level'],p['points'],p['title'],'|',p['reasons'],p['limits'])
    print('   total',sum(x['additions']+x['deletions'] for x in d['files']),len(d['files']),'files',[x['path'] for x in d['files']][:12],d['mergeable_state'],'| checks',{k:v for k,v in d.items() if 'check' in k and k!='files'} if o in('requests','pandas') else [c for c in d.get('checks',[]) if c.get('conclusion') not in('success','skipped','neutral')][:5])
    for q,z in P.items():
      if q!=p['number'] and z['detail']:
        s=mine&{x['path'] for x in z['detail']['files']}
        if s: print('      overlap',q,sorted(s)[:6])
