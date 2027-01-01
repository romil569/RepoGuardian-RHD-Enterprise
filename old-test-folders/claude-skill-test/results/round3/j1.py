from j import *
o=sys.argv[1];e,f=load(o);I={i['number']:i for i in e['issues']}
S=[r for r in f['release_signals'] if r['strength']!='change wording only'];S.sort(key=lambda r:("names a published release","labelled regression","opened shortly after a release").index(r['strength']))
from collections import Counter
print('RELEASE',Counter(r['strength'] for r in f['release_signals']),[(r['tag'],r['published_at'][:10]) for r in e['releases']][:14])
for s in S[:15]:
  i=I[s['number']];t=i['title']+'\n'+a.prose(i['body']);print('=====',s['number'],i['title'],i['labels'],i['created_at'][:10],'|',s['strength'],s['releases'],s['versions_without_release'])
  for m in list(a.CHANGE_TEXT.finditer(t))[:4]: print('   trigger:',repr(t[max(0,m.start()-140):m.end()+140]))
  print('   BODY',flat(a.prose(i['body']))[:700])
print('SECURITY',sum(bool(r['security']) for r in f['issues']))
for r in [r for r in f['issues'] if r['security']]:
  i=I[r['number']];t=i['title']+'\n'+a.prose(i['body']);print('=====',r['tier'],r['number'],i['title'],i['labels'],r['security'])
  for k,p in a.SECURITY_TEXT.items():
    for m in list(p.finditer(t))[:3]: print('   ',k,repr(t[max(0,m.start()-150):m.end()+150]))
print('MISSING',sum(bool(r['missing']) for r in f['issues']))
for r in [r for r in f['issues'] if r['missing']][:12]: print('=====',r['number'],I[r['number']]['title'],I[r['number']]['labels'],r['missing'],len(I[r['number']]['body']),'\n   ',flat(I[r['number']]['body'])[:1500])
