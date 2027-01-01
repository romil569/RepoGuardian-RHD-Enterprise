import json,re
O="."
def load(n):
    s=open(n,encoding="utf8").read().strip(); d=json.JSONDecoder(); out=None; i=0
    while i<len(s):
        v,i=d.raw_decode(s,i)
        out=v if out is None else out+v
        while i<len(s) and s[i].isspace(): i+=1
    return out
print("GitHub read:",open("gh-fetched-at.txt").read().split())
for n in ("requests","demo"):
    mix=load(f"real-{n}-issues-and-pulls-open.json"); gi={x["number"] for x in mix if "pull_request" not in x}; gp={x["number"] for x in load(f"real-{n}-pulls-open.json")}
    gr=load(f"real-{n}-releases.json"); tags=load(f"real-{n}-tags.json")
    ai=load(f"app-{n}-issues.json"); ap=load(f"app-{n}-pull-requests.json"); ar=load(f"app-{n}-releases.json")
    oi={x["github_issue_number"] for x in ai if x["state"]=="OPEN"}; op={x["github_pr_number"] for x in ap if x["state"]=="OPEN"}
    print(f"\n== {n}: repository updated {load(f'real-{n}-repo.json')['updated_at']}")
    print(f"open issues   GitHub {len(gi)}  app {len(oi)}  missing in app {sorted(gi-oi)}  open in app only {sorted(oi-gi)}")
    print(f"open PRs      GitHub {len(gp)}  app {len(op)}  missing in app {sorted(gp-op)}  open in app only {sorted(op-gp)}")
    gt={x["tag_name"] for x in gr}; at={x["tag"] for x in ar}
    print(f"releases      GitHub {len(gt)} (drafts {sum(x['draft'] for x in gr)}, tags at least {len(tags)})  app {len(at)}  missing {sorted(gt-at)}  extra {sorted(at-gt)}")
    print(f"app rows in total: issues {len(ai)} pull requests {len(ap)}")
    j=json.dumps(load(f"job-{n}-final.json")); 
    r=load(f"app-{n}.json"); print("repo keys",list(r)[:40]); 
    p=r.get("profile") or {}; print("profile from API",{k:p.get(k) for k in("files_read","files_eligible","limited","head_sha","tree_truncated_by_github")})
    print("in job",re.findall(r'"files_(?:read|eligible)": \d+',j)[:4])
    tree=load(f"real-{n}-tree.json"); print("tree files",sum(x["type"]=="blob" for x in tree["tree"]),"py",sum(x["path"].endswith(".py") for x in tree["tree"]),"HEAD",load(f"real-{n}-commits.json")[0]["sha"])
