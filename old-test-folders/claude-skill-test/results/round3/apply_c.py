import re,hashlib
WANT=dict(analyze='87568be41dec5f21e4fad647ba21390c669a9fff9fd852f470dee4f82ae3a662',collect='07096629c7d2d833251da9d5f67b2310cfb51406844965b3a57219976d4a9bd6',report='27ef3a4de093ab95fac9b1e6ea6da248a2aa2107c11a22d3bdb6177f81e3456c',validate_report='2be04468312e3219a46ad919c0c185dbf3d196fde90dc4972049a36fd6e17b49')
files={};cur=None
for l in open('step1.diff',encoding='utf-8',newline='').read().split('\n'):
  if l.startswith('--- a/'): cur=files.setdefault(l[6:],[])
  elif l.startswith('+++ b/') : pass
  elif l.startswith('@@'):
    m=re.match(r'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@',l);cur.append([int(m[1]),int(m[2] or 1),int(m[4] or 1),[],[]])
  elif l[:1]=='-': cur[-1][3].append(l[1:])
  elif l[:1]=='+': cur[-1][4].append(l[1:])
new={}
for n,H in files.items():
  src=open('scripts/'+n,encoding='utf-8',newline='').read().replace('\r\n','\n').split('\n');out=[];pos=0
  for s,c,a,old,add in H:
    assert (len(old),len(add))==(c,a),(n,s,'count')
    at=s-1 if c else s
    out+=src[pos:at]
    if src[at:at+c]!=old: print('OLD TEXT DIFFERS',n,s);[print(' file',x,'\n diff',y) for x,y in zip(src[at:at+c],old) if x!=y]
    out+=add;pos=at+c
  new[n]='\n'.join(out+src[pos:])
for k,w in WANT.items():
  t=new.get(k+'.py') or open(f'scripts/{k}.py',encoding='utf-8',newline='').read().replace('\r\n','\n')
  h=hashlib.sha256(t.encode()).hexdigest();print(k,h,'MATCH' if h==w else 'DIFFERENT, want '+w);open(f'scripts/{k}.py','w',encoding='utf-8',newline='\n').write(t)
