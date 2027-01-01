import json,sys
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8')
for d in sorted(Path('ten4').iterdir()):
    f=d/'results.json'
    if not f.exists(): continue
    r=json.loads(f.read_text(encoding='utf-8')); s=r['speed']
    print(d.name,'|',s['model_gb'],s['gpu_percent'],s['load_seconds'],s['first_word_seconds'],s['tokens_per_second'],s['plan_seconds_all'],s['seconds_per_bug'],s['slowest'],f"{r['correct']}/{r['of']}",'wrong',s['wrong_but_passed'],r['minutes'],'min')
    print('   ',' '.join(f"{x['id']}:{'OK' if x['correct'] else x['status']}({x['seconds']})" for x in r['rows']))
