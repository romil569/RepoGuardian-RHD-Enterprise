import json,sys
sys.stdout.reconfigure(encoding='utf-8')
s=json.load(open(sys.argv[1],encoding='utf-8'))
for f in s['findings']: print('-',f['id'],f['category'],f.get('status'),f.get('file'),f.get('line'),'|',f['title'],'|',str(f.get('reason'))[:300],'| change:',str(f.get('change'))[:200])
