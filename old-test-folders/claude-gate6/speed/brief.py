import re,sys,json
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8')
d,ids=sys.argv[1],sys.argv[2].split(',')
log=(Path(d)/'log.txt').read_text(encoding='utf-8')
for i in ids:
    a=re.search(r'^\[[^\]]*\] --- '+re.escape(i)+':',log,re.M)
    if not a: print('no section',i); continue
    part=log[a.start():log.find('=== '+i+':',a.end())]; print('\n######',d,i)
    for line in part.splitlines():
        if line.startswith('<<<'):
            m=re.match(r'<<< \(([\d.]+)s\) (.*)',line); o=json.loads(m[2]); print(m[1],'s',{k:(v if k in('edits','test_code','why','problem') else str(v)[:260]) for k,v in o.items() if k not in('commit_message','risk')})
        elif re.match(r'!!!|HDR STOPPED|The test |The edit|E  |\[[^\]]*\] rejected|\[[^\]]*\] step .*False',line): print('   ',line[:420])
