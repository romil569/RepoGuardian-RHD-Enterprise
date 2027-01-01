import json,sys,re
sys.path.insert(0,'scripts');sys.dont_write_bytecode=True
sys.stdout.reconfigure(encoding='utf-8')
import analyze as a, collect as c
def load(o): return [json.load(open(o+'/'+n,encoding='utf-8')) for n in('evidence.json','findings.json')]
def flat(t): return ' '.join(t.split())
