from lab import *
import collect as c,subprocess,re
from concurrent.futures import ThreadPoolExecutor
red=c.Redactor()
ns=[int(x) for x in sys.argv[1].split(',')];lim=int(sys.argv[2])
def get(n): return n,json.loads(subprocess.run(['gh','api',f'repos/celery/celery/issues/{n}'],capture_output=True,check=True).stdout.decode('utf-8'))
for n,i in ThreadPoolExecutor(6).map(get,ns):
  t=red.clean(i['body'],str(n));t=re.sub(r'<details>.*?</details>','',re.sub(r'<!--.*?-->','',t,flags=re.S),flags=re.S)
  k=max(t.find('Minimally Reproducible'),t.find('Expected Behavior'),0)
  t=re.sub(r'\w+://[^\s/]*@','[URL-CREDENTIAL]@',' '.join(t[k:].split()));print('=====',n,i['title'],'\n',t[:lim])
