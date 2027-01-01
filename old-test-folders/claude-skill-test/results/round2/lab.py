import json,sys
sys.path.insert(0,'../../src/agensi-skill/scripts');sys.dont_write_bytecode=True
sys.stdout.reconfigure(encoding='utf-8')
import analyze as a
def load(o): return [json.load(open(o+'/'+n,encoding='utf-8')) for n in('evidence.json','findings.json')]
def body(i,n): return ' '.join(a.prose(i['body']).split())[:n]
