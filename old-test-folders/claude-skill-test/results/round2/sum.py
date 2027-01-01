import json,sys,subprocess
sys.stdout.reconfigure(encoding='utf-8')
S=sys.argv[1]
for o in sys.argv[2:]:
  d=f'results/round2/{o}';print(subprocess.run([sys.executable,S+'/analyze.py',d+'/evidence.json'],capture_output=True,text=True,check=True).stdout.strip());f=json.load(open(d+'/findings.json',encoding='utf-8'));e=json.load(open(d+'/evidence.json',encoding='utf-8'))
  T={i['number']:i['title'][:75] for i in e['issues']}
  for p in f['duplicate_pairs']: a,b=p['issues'];print('  dup',a,b,p['similarity'],p['strength'],'|',T[a],'||',T[b],p['shared_terms'])
  for s in f['release_signals']: print('  rel',s['number'],s['strength'],s['releases'],s['versions_without_release'],'|',T[s['number']])
  for r in f['issues']:
    if r['security']: print('  sec',r['tier'],r['number'],r['security'],T[r['number']])
  for r in f['issues']:
    if r['missing']: print('  mis',r['number'],r['kind'],r['kind_basis'],r['missing'],T[r['number']])
