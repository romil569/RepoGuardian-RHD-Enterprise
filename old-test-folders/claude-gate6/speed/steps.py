import re,json,glob,sys
sys.stdout.reconfigure(encoding='utf-8')
for f in sorted(glob.glob('practice4/*/log.txt')+glob.glob('ten4/*-fast/log.txt')):
    for m in re.finditer(r'^<<< \([\d.]+s\) (.*)$',open(f,encoding='utf-8').read(),re.M):
        o=json.loads(m[1])
        if 'expects' in o: print(f.split('/')[-1] if '/' in f else f.replace('\\','/').split('/')[-2],'steps',len(o['steps']),'rule',len(o['rule']),'same',o['same'],'| right',repr(o['right'])[:50],'| expects',repr(o['expects'])[:50])
        elif 'problem' in o and 'asked' in o and o['problem']!='none': print('   REVIEW NO',f,'asked',len(o['asked']),'why',len(o['why']),o['problem'])
