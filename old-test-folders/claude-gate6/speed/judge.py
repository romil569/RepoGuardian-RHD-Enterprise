import re,json,sys
sys.stdout.reconfigure(encoding='utf-8')
for d in sys.argv[1:]:
    log=open(f'{d}/log.txt',encoding='utf-8').read(); cur=''
    for line in log.splitlines():
        m=re.match(r'\[[^\]]*\] --- (\S+):',line)
        if m: cur=m[1]
        m=re.match(r'<<< \([\d.]+s\) (.*)',line)
        if m:
            o=json.loads(m[1])
            if 'right_reason' in o: print(d,cur,o['right_reason'],'|',o['why'][:170].replace('\n',' '))
