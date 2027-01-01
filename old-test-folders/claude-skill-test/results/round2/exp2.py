import json,re,sys,math
sys.path.insert(0,'src/agensi-skill/scripts');sys.stdout.reconfigure(encoding='utf-8')
import analyze as a
from collections import Counter
from datetime import timedelta
LAB={'requests':({(3759,6890),(3829,6886),(6735,7188),(5348,5950),(4687,5503),(3186,5503),(3186,4687),(5217,7122),(5449,7122),(5217,5449),(4871,5000)},{(5316,7040),(5011,5153),(4601,5726),(6282,6808)}),
'pandas':({(73333,73336),(73333,73337),(73333,73338),(59111,59112)},{(73321,73322),(72567,72568)}),'demo':({(8,10)},set())}
ENV=re.compile(r'^#+ [^\n]*(?:version|environment|system info|output of)[^\n]*\n.*?(?=^#+ |\Z)',re.I|re.M|re.S)
def topic(body,inline=True):
    b=re.sub(r'<details>.*?(?:</details>|\Z)',' ',body or '',flags=re.S|re.I);b=ENV.sub('',b)
    b=a.visible(b);b=re.sub(r"(```|~~~).*?(?:\1|\Z)","\n",b,flags=re.S)
    b=re.sub(r'^(?: {4}|\t|>).*$|^\s*(?:File ".*|Traceback .*)$|^\s*["\w.()/ -]{1,30}\s*[:=]\s*\S*\s*$','',b,flags=re.M)
    if not inline: b=re.sub(r'`[^`\n]*`',' ',b)
    return re.sub(r'https?://\S+|(?:[\w.-]*/){2,}[\w.-]+',' ',b)
def words(t):
    out=[]
    for w in a.tokens(t):
        if len(w)>30 or re.search(r'\d.*\d.*\d',w): continue
        out.append(w)
        if '_' in w: out+= [x for x in w.split('_') if len(x)>2 and x not in a.STOPWORDS]
    return out
IDENT=re.compile(r"\b(?:\w*[A-Za-z0-9]_\w+|__\w+|[a-z]+[A-Z]\w*|[A-Z]+[a-z]+[A-Z]\w*|\w+(?:\.\w+)+\b|\w+(?=\())")
W=1.0;SPLIT=False
def words(t):
    out=[]
    for w in a.tokens(t):
        if len(w)>30 or re.search(r'\d.*\d.*\d',w): continue
        out.append(w)
    return out
def names(t):
    return {w for m in IDENT.findall(t)+re.findall(r'`([^`\n]*)`',t) for w in a.tokens(m)}
def vec(docs,ids):
    df=Counter(w for d in docs.values() for w in d);V={}
    for n,d in docs.items():
        w={k:(1+math.log(c))*math.log(1+len(docs)/df[k])*(W if k in ids else 1) for k,c in d.items()};z=math.sqrt(sum(v*v for v in w.values())) or 1;V[n]={k:v/z for k,v in w.items()}
    return V
def cos(x,y): return sum(v*y[k] for k,v in x.items() if k in y)
TV=re.compile(r'\d+\.[\dx]+')
for W in (1.0,.5,.3):
 for o,(T,P) in list(LAB.items())[:2]:
   e=json.load(open(f'results/round2/{o}/evidence.json',encoding='utf-8'));I={i['number']:i for i in e['issues'] if not i['bot']}
   ids=set().union(*(names(i['title']+'\n'+(i['body'] or '')[:3000]) for i in I.values()));tv=vec({n:Counter(words(i['title'])) for n,i in I.items()},ids);bv=vec({n:Counter(words(topic(i['body'])[:1500])) for n,i in I.items()},ids);mv=vec({n:Counter(words(i['title'])*3+words(topic(i['body'])[:1500])) for n,i in I.items()},ids)
   err={n:set(a.EXCEPTION.findall(a.text_of(i))) for n,i in I.items()}
   rows=[];ns=sorted(I)
   for x,l in enumerate(ns):
     for r in ns[x+1:]:
       if 'open' not in (I[l]['state'],I[r]['state']): continue
       t,b,m=cos(tv[l],tv[r]),cos(bv[l],bv[r]),cos(mv[l],mv[r])
       f=.6 if err[l] and err[r] and not err[l]&err[r] else 1
       g=.6 if I[l]['author']==I[r]['author'] and abs(a.when(I[l]['created_at'])-a.when(I[r]['created_at']))<=timedelta(days=7) and len(I)>20 else 1
       rows.append(((l,r),t,b,m,f,g))
   for name,fn in {'mix':lambda t,b,m:m,'sqrt':lambda t,b,m:math.sqrt(t*b),'avg':lambda t,b,m:.5*t+.5*b,'mixsqrt':lambda t,b,m:.5*m+.5*math.sqrt(t*b)}.items():
     s=sorted(((fn(t,b,m)*f*g,p) for p,t,b,m,f,g in rows),reverse=True);pos={p:(k+1,round(v,2)) for k,(v,p) in enumerate(s)}
     print(W,o,name,'TRUE',sorted([pos[p]+(p,) for p in T]),'PLAUS',sorted(pos[p]+(p,) for p in P if p in pos))
     if name in('mix','mixsqrt') and W<1: [print('    ',round(v,2),p,'T' if p in T else 'P' if p in P else '-',I[p[0]]['title'][:62],'||',I[p[1]]['title'][:62]) for v,p in s[:12]]
