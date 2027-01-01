import json,re,sys,math
sys.path.insert(0,sys.argv[1]);sys.stdout.reconfigure(encoding='utf-8')
import analyze as a
from collections import Counter
LAB={'requests':({(3759,6890),(3829,6886),(6735,7188),(5348,5950),(4687,5503),(3186,5503),(3186,4687),(5217,7122),(5449,7122),(5217,5449),(4871,5000)},{(5316,7040),(5011,5153),(4601,5726),(6282,6808),(5692,7648)}),
'pandas':({(73333,73336),(73333,73337),(73333,73338),(59111,59112)},{(73321,73322),(72567,72568)})}
for o,(T,P) in LAB.items():
  e=json.load(open(f'results/round2/{o}/evidence.json',encoding='utf-8'));a.DUPLICATE_MIN=0.0
  src=open(sys.argv[1]+'/analyze.py',encoding='utf-8').read()
  ns={};exec(compile(src.replace('p["similarity"])[:20]','p["similarity"])').replace('DUPLICATE_MIN = ','DUPLICATE_MIN = 0*'),'x','exec'),{'__name__':'x'}|ns,ns) if 0 else None
  import types;m=types.ModuleType('m');exec(re.sub(r'p\["similarity"\]\)\[:\w+\]','p["similarity"])',re.sub(r'DUPLICATE_MIN = [\d.]+','DUPLICATE_MIN = 0.0',src)),m.__dict__)
  r=m.duplicates(e['issues']);pos={tuple(p['issues']):(k+1,p['similarity']) for k,p in enumerate(r)}
  print(o,'true',{k:pos.get(k) for k in sorted(T)});print('   plausible',{k:pos.get(k) for k in sorted(P)})
