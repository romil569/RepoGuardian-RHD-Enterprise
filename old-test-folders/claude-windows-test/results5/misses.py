import json,re
L=lambda n:json.load(open("github/"+n,encoding="utf8"))
REG=re.compile(r"regress|used to work|(?:stopped|no longer|not) work\w*(?: any ?more)?\b.{0,40}(?:after|since)|(?:after|since|when) (?:the |an? |i |we )?(?:last |latest |recent )?(?:upgrad\w*|updat\w*)|work(?:s|ed) (?:fine |well |ok |perfectly |correctly )?(?:on|in|with|under|until|before) (?:\w+ )?(?:version )?v?\d+\.\d+|(?:since|after|from|starting with|as of|introduced in|broke\w* (?:in|by|since)) (?:\w+ )?(?:version |release )?v?\d+\.\d+|breaking change|downgrad|roll(?:ed|ing)? back|previous(?:ly)? (?:version|work)|broken (?:in|since)|3\.2\.0|2\.34\.0|pin(?:ning)? .{0,20}version",re.I)
SEC=re.compile(r"secur|vulnerab|CVE-|attack|malicious|injection|leak|credential|MITM|exploit|plain ?text|password|token|verify=False|smuggl|ssrf|sanitiz",re.I)
import sys
for r in sys.argv[2:]:
    iss=[x for p in L(r+"-open.json") for x in p if "pull_request" not in x]
    pat={"reg":REG,"sec":SEC}[sys.argv[1]]
    print("=====",r,len(iss))
    for x in sorted(iss,key=lambda x:x["number"]):
        t=x["title"]+"\n"+re.sub(r"```.*?(?:```|\Z)"," ",x["body"] or "",flags=re.S)
        m=[re.sub(r"\s+"," ",t[max(0,k.start()-70):k.end()+60]) for k in pat.finditer(t)]
        if m: print(f"#{x['number']} {x['title'][:90]} {[l['name'] for l in x['labels']]} :: "+" || ".join(m[:3]))
