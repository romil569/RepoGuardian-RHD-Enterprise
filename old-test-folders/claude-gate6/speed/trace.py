import re,sys
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8')
d,ids=sys.argv[1],sys.argv[2].split(',')
log=(Path(d)/'log.txt').read_text(encoding='utf-8')
for i in ids:
    a=re.search(r'^\[[^\]]*\] --- '+re.escape(i)+':',log,re.M); 
    if not a: print('no section',i); continue
    b=log.find('=== '+i+':',a.end()); part=log[a.start():b]
    print('\n######',i)
    for m in re.finditer(r'^(<<<|!!!|\[[^\]]*\] (?:test|failed|rejected|step)|That did not|The test |HDR STOPPED|The edit|E  ).*',part,re.M): print(m.group(0)[:1500])
