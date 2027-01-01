import json
i=json.load(open("run7/demo-issues.json",encoding="utf-8")); c=json.load(open("run7/demo-comments.json",encoding="utf-8"))
if isinstance(i,dict): print(i); raise SystemExit
i=[x for x in i if "pull_request" not in x]
print(len(i),"open issues;",len(c),"comments in the repo")
for x in sorted(i,key=lambda x:x["number"]):
    print(f"\n=== #{x['number']} {x['title']} | labels {[l['name'] for l in x['labels']]} | comments {x['comments']}\n{x['body']}")
    for m in c:
        if m["issue_url"].endswith("/"+str(x["number"])): print(f"--- comment by {m['user']['login']} {m['created_at']}:\n{m['body']}")
