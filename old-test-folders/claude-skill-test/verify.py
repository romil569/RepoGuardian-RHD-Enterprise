"""Independent comparison: re-read GitHub with plain gh calls and compare every reported value."""
import json,subprocess,sys,re
from datetime import datetime,timedelta
def gh(p):
    return json.loads(subprocess.run(['gh','api',p],capture_output=True).stdout.decode('utf-8'))
def every(p,most=60):
    out=[]
    for page in range(1,most+1):
        got=gh(f'{p}&per_page=100&page={page}');out+=got
        if len(got)<100: break
    return out
o,repo=sys.argv[1:];f=json.load(open(o+'/findings.json',encoding='utf-8'));R='repos/'+repo;bad=[];n=0
def eq(what,a,b):
    global n;n+=1
    if a!=b: bad.append((what,a,b))
B=gh(R)['default_branch'];cov=f['coverage'];allx=every(R+'/issues?state=open');iss={i['number']:i for i in allx if 'pull_request' not in i};prs={p['number']:p for p in every(R+'/pulls?state=open')}
mine={i['number'] for i in f['issues']};eq('issues',mine-set(iss),set())
if cov['issues']['status']=='complete': eq('all issues',mine,set(iss))
eq('open issue total',f['totals']['open_issues'],len(iss))
if cov['pull_requests']['status']=='complete': eq('prs',{p['number'] for p in f['pull_requests']},set(prs))
now=datetime.fromisoformat(f['collected_at']);D=lambda s:datetime.fromisoformat(s.replace('Z','+00:00'))
for i in f['issues']:
    g=iss.get(i['number'])
    if not g: continue
    for k,v in(('title',g['title']),('url',g['html_url']),('labels',[l['name'] for l in g['labels']]),('comments',g['comments']),('age_days',(now-D(g['created_at'])).days)): eq((i['number'],k),i[k],v)
for p in [p for p in f['pull_requests'] if p['level']!='not assessed']:
    g=gh(f"{R}/pulls/{p['number']}");fl=gh(f"{R}/pulls/{p['number']}/files?per_page=100");c=gh(f"{R}/commits/{g['head']['sha']}/check-runs?per_page=100")['check_runs'];r=gh(f"{R}/pulls/{p['number']}/reviews")
    eq((p['number'],'title'),p['title'],g['title']);eq((p['number'],'files'),p['files'],[x['filename'] for x in fl][:15]);eq((p['number'],'bot'),p['bot'],g['user']['type']=='Bot')
    fails=sorted({x['name'] for x in c if x['conclusion'] in('failure','timed_out','startup_failure')});said=[x for x in p['reasons'] if x.startswith('failing')]
    eq((p['number'],'fails'),said,['failing checks: '+', '.join(fails[:3])] if fails else []);eq((p['number'],'nochecks'),any('no check runs' in l for l in p['limits']),not c)
    eq((p['number'],'approved'),'no approving review yet' in p['limits'],not any(x['state']=='APPROVED' for x in r))
    eq((p['number'],'conflict'),'has merge conflicts' in p['reasons'],g['mergeable_state']=='dirty')
rel=gh(R+'/releases?per_page=30');eq('releases',[(r['tag'],r['published_at']) for r in f['latest_releases']],[(r['tag_name'],r['published_at']) for r in rel][:5])
b=gh(R+'/branches/'+B);eq('commit',f['commit'],b['commit']['sha']);t={x['path'] for x in gh(R+'/git/trees/'+B+'?recursive=1')['tree'] if x['type']=='blob'};eq('files',f['structure']['files'],len(t))
for p in f['pull_requests']:
    for x in p['suggested_tests']: eq(('test file',x),x in t,True)
v={r['name']:r['value'] for r in f['indicators']}
eq('dev',v['Recent development'],f"last commit on {B} {(now-D(b['commit']['commit']['committer']['date'])).days} days ago")
if len(iss)>=5 and v['Stale open issues'][0].isdigit():
    s=sum((now-D(i['updated_at'])).days>=90 for i in iss.values());q=sum(i['comments']==0 and (now-D(i['created_at'])).days>=14 for i in iss.values())
    eq('stale',v['Stale open issues'].split(' not')[0],f'{s} of {len(iss)}');eq('quiet',v['Unanswered issues'].split(' open')[0],f'{q} of {len(iss)}')
low={x.lower() for x in t};import sys as _s;_s.stdout.reconfigure(errors='replace');print(repo,'values compared',n,'mismatches',len(bad));[print('  ',x) for x in bad]
print('  basics:',v['Project basics'],'| actual', [k for k in('readme.md','license','contributing.md','security.md') if k in low],[x for x in t if x.startswith('.github/workflows')])
