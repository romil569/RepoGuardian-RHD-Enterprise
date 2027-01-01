import json,sys,time,subprocess,urllib.request
model=sys.argv[1]; ctxs=[int(x) for x in sys.argv[2:]]
B="http://127.0.0.1:11434"
def post(p,d): return urllib.request.urlopen(urllib.request.Request(B+p,json.dumps(d).encode(),{"Content-Type":"application/json"}),timeout=300)
code=open("fresh/backend/app/services/hdr_engine.py",encoding="utf-8").read()[:11000]
def ask(ctx,tag):
    # a different first line for each call, so the prompt cache cannot help
    d={"model":model,"stream":True,"think":False,"keep_alive":"5m","options":{"num_ctx":ctx,"num_predict":250,"temperature":0.1,"seed":1},"messages":[{"role":"user","content":f"Run {tag} {time.time()}\nFind the most likely bug in this Python code and explain the fix in detail.\n\n{code}"}]}
    t=time.monotonic(); first=None; think=0; last={}
    for line in post("/api/chat",d):
        last=json.loads(line); m=last.get("message") or {}
        if m.get("thinking"): think+=len(m["thinking"])
        if first is None and (m.get("content") or m.get("thinking")): first=time.monotonic()-t
    g=lambda k:(last.get(k) or 0)
    return {"model":model,"ctx":ctx,"run":tag,"load_s":round(g("load_duration")/1e9,2),"first_token_s":round(first or -1,2),"prompt_tokens":g("prompt_eval_count"),"prompt_tps":round(g("prompt_eval_count")/max(g("prompt_eval_duration")/1e9,1e-9)),"answer_tokens":g("eval_count"),"answer_tps":round(g("eval_count")/max(g("eval_duration")/1e9,1e-9),1),"total_s":round(time.monotonic()-t,2),"thinking_chars":think}
def sh(*a): return subprocess.run(a,capture_output=True,text=True).stdout.strip()
for c in ctxs:
    post("/api/generate",{"model":model,"keep_alive":0}).read(); time.sleep(3)
    print("GPU free before (MiB):",sh("nvidia-smi","--query-gpu=memory.free","--format=csv,noheader"),flush=True)
    for tag in ("cold","warm"): print(json.dumps(ask(c,tag)),flush=True)
    ps=json.load(urllib.request.urlopen(B+"/api/ps"))["models"]
    print([(m["name"],m["context_length"],f"{100*m['size_vram']/m['size']:.0f}% GPU",f"{m['size']/1e9:.1f} GB") for m in ps],"|",sh("ollama","ps").splitlines()[-1],flush=True)
post("/api/generate",{"model":model,"keep_alive":0}).read()
