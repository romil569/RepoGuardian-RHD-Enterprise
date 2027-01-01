# Read-only GitHub data used to check the statements (gh api GET only).
import json,subprocess,concurrent.futures as f,base64,os
R="repos/psf/requests/"; D="repos/romil569/RepoGuardian-Demo/"
def gh(p,*a):
    x=subprocess.run(["gh","api","-X","GET",p,*a],capture_output=True); 
    return x.stdout.decode("utf8") if x.returncode==0 else json.dumps({"error":x.stderr.decode("utf8")})
os.makedirs("check",exist_ok=True); os.makedirs("check/src",exist_ok=True)
dup=[7140,7141,7442,7443,6238,7593,6735,6860,5258,6453,7643,7655,7648,7651,4601,4934,7638,4486,5021,5411,5746,6245,7653,4325,4425,4842,4965]
jobs={f"issue-{n}":(R+f"issues/{n}",) for n in dup}
jobs|={f"issue-{n}-comments":(R+f"issues/{n}/comments?per_page=100",) for n in dup[:16]}
jobs|={f"demo-issue-{n}":(D+f"issues/{n}",) for n in range(1,15)}
jobs|={f"pr-{n}":(R+f"pulls/{n}",) for n in(7413,7184,7065,7213,7415,7051)}|{f"pr-{n}-files":(R+f"pulls/{n}/files?per_page=100",) for n in(7413,7184,7065,7213,7415,7051)}
jobs["closed-week"]=("search/issues?per_page=100&q=repo:psf/requests+closed:>=2026-12-22",)
jobs["opened-week"]=("search/issues?per_page=100&q=repo:psf/requests+created:>=2026-12-22",)
jobs["merged-since"]=("search/issues?per_page=100&q=repo:psf/requests+is:pr+is:merged+merged:>=2026-05-13",)
jobs["commits-since"]=(R+"commits?per_page=100&since=2026-05-13T00:00:00Z",)
tree=json.load(open("real-requests-tree.json",encoding="utf8"))["tree"]
with f.ThreadPoolExecutor(8) as ex:
    for k,v in zip(jobs,ex.map(lambda a:gh(*a),jobs.values())): open(f"check/{k}.json","w",encoding="utf8").write(v)
    want=[t for t in tree if t["type"]=="blob" and t["path"].rsplit(".",1)[-1] in("py","toml","cfg","md","yml","yaml","txt","rst","in")]
    def blob(t): return t["path"],base64.b64decode(json.loads(gh(R+"git/blobs/"+t["sha"]))["content"])
    for p,b in ex.map(blob,want): open("check/src/"+p.replace("/","__"),"wb").write(b)
print(len(jobs),"api reads,",len(want),"files"); print([k for k in jobs if '"error"' in open(f"check/{k}.json",encoding="utf8").read()[:12]])
