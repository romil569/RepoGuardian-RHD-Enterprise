import json,sys
sys.stdout.reconfigure(encoding='utf-8')
o,what=sys.argv[1:3];n=int(sys.argv[3]) if len(sys.argv)>3 else 999;L=int(sys.argv[4]) if len(sys.argv)>4 else 900
import re
e=json.load(open(o+'/evidence.json',encoding='utf-8'));f=json.load(open(o+'/findings.json',encoding='utf-8'))
I={i['number']:i for i in e['issues']}
def s(k,L=L): i=I[k];print(f"#{k} [{i['state']}] {i['title']} | labels {i['labels']} | {i['created_at'][:10]} c{i['comments']} r{i['reactions']}\n   "+' '.join(i['body'].split())[:L])
if what=='dup':
  for p in f['duplicate_pairs'][:n]: print('=====',p['issues'],p['similarity'],p['strength'],p['shared_terms']);[s(k) for k in p['issues']]
if what=='sec':
  for r in [r for r in f['issues'] if r['security']][:n]: print('=====',r['tier'],r['security']);s(r['number'])
if what=='miss':
  for r in [r for r in f['issues'] if r['missing']][:n]: print('=====',r['kind'],r['kind_basis'],r['missing']);s(r['number'])
if what=='rel':
  for r in f['release_signals'][:n]: print('=====',r['strength'],r['releases'],r['versions_without_release']);s(r['number'])
  print('total',len(f['release_signals']))
