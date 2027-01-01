import json,glob,sqlite3
for t in("requests","httpie","demo"):
    a=json.load(open(f"raw-{t}-q01.json",encoding="utf8"))
    if t=="requests": print(a.keys())
    for c in a["artifacts"][0]["data"]["checks"]: print(t,c["name"],c["status"],[(e.get("github_number") or e.get("file_path")) for e in c["evidence"]])
    s=json.load(open(f"raw-{t}-q03.json",encoding="utf8")); print("  sec sources",[(x.get("github_number"),x.get("file_path"),x.get("start_line")) for x in s["sources"]])
db=sqlite3.connect("file:../app4/RepoGuardian-improved/backend/repoguardian-prompt2.db?mode=ro",uri=True)
print([r[0] for r in db.execute("select name from sqlite_master where type='table'")])
for r in db.execute("select id,full_name from repositories").fetchall():
    print(r,[(t,db.execute(f"select count(*),sum(state='OPEN') from {t} where repository_id=?",(r[0],)).fetchone()) for t in("issues","pull_requests")])
    print(json.loads(db.execute("select sync_state from repositories where id=?",(r[0],)).fetchone()[0]).get("coverage"))
    p=json.loads(db.execute("select profile from repositories where id=?",(r[0],)).fetchone()[0]); print(p.keys()); print(p["modules"],p.get("cycles"),p["languages"],p["secret_findings"],p["technologies"],p["todos"])
m=lambda n:[(x["number"],x["title"][:70]) for x in json.load(open(f"github/{n}-merged.json",encoding="utf8"))["items"]]
print("merged req",len(m("requests")),"httpie",m("httpie"))
