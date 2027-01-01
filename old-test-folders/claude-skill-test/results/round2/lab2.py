from lab import *
e,f=load('celery');I={i['number']:i for i in e['issues']}
for n in (6482,7173,10969,11055,11099,7139): print('=====REL',n,I[n]['title'],'\n',body(I[n],2200))
for r in [r for r in f['issues'] if r['missing']][:15]: print('=====MISS',r['number'],r['missing'],len(I[r['number']]['body']),'\n',' '.join(I[r['number']]['body'].split())[:1700])
