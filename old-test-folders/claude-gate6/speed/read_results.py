import json,sys
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8')
for d in sys.argv[1:]:
    r=json.loads((Path(d)/'results.json').read_text(encoding='utf-8'))
    print('#####',d,r['minutes'],'min',r['gpu'],'main untouched',r['main_untouched'],r['stats'])
    for x in r['rows']:
        print('--',x['id'],'|',x['what'],'|',x['category'],x['status'],'correct',x['correct'],x['seconds'],'s attempts',x.get('attempts'),'WHY',x.get('why') or x.get('reason'))
        if x['status']=='COMMITTED' and not x['correct']: print(x['diff'])
