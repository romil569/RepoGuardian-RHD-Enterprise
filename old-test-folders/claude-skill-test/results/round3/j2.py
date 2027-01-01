from j import *
o=sys.argv[1];e,f=load(o);P={p['number']:p for p in e['pulls']}
src=lambda z:{x['path'] for x in z['files'] if a.is_source(x['path'])}
R=[p for p in f['pull_requests'] if P[p['number']]['detail']];print('PRs read',len(R),'reasons',sum(len(p['reasons']) for p in R))
for p in R[:20]:
  d=P[p['number']]['detail'];print('==',p['number'],p['level'],p['points'],p['title'][:90],'|',p['reasons'],'|',p['limits'])
  ov={q:sorted(src(d)&src(z['detail']))[:3] for q,z in P.items() if q!=p['number'] and z['detail'] and src(d)&src(z['detail'])}
  paths=[(x['path'],x['additions'],x['deletions'],x.get('code_lines')) for x in d['files']]
  print('    n',len(paths),'lines',sum(x['additions']+x['deletions'] for x in d['files'] if 'lock' not in x['path']),d['mergeable_state'],'| bad',[(k['name'],k['conclusion']) for k in d['checks'] if k.get('conclusion') not in('success','skipped','neutral')][:6],'| reviews',[(r['user'],r['state']) for r in d['reviews'] if r['state']!='COMMENTED'][-4:],'| overlap',ov);print('    ',paths[:9])
