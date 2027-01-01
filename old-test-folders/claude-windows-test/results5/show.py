import json,sys,re
r=sys.argv[1]; cn=int(sys.argv[2])
for n in sys.argv[3:]:
    x=json.load(open(f"github/det/{r}-{n}.json",encoding="utf8")); c=[y for p in json.load(open(f"github/det/{r}-{n}-c.json",encoding="utf8")) for y in p]
    b=re.sub(r"<!--.*?-->","",x["body"] or "",flags=re.S); b=re.sub(r"\n\s*\n+","\n",b)
    print(f"\n#### {r} #{n} [{x['state']} {x.get('state_reason')}] {x['title']} | labels {[l['name'] for l in x['labels']]} | {x['created_at'][:10]} | comments {len(c)}\n{b[:cn]}{' …CUT '+str(len(b)) if len(b)>cn else ''}")
    for y in c[:3]: print("   >>",y["user"]["login"],y["author_association"],re.sub(r"\s+"," ",y["body"])[:260])
