import json
i=[x for x in json.load(open("run7/demo-issues.json",encoding="utf-8")) if "pull_request" not in x]
print(max(len(x["body"] or "") for x in i), sum(len(x["body"] or "") for x in i))
