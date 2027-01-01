cd "$(dirname "$0")"
FE="$(cygpath -m "$PWD/../app5/RepoGuardian-improved/frontend")"
powershell -NoProfile -ExecutionPolicy Bypass -File "$(cygpath -w ../app5/RepoGuardian-improved/scripts/doctor.ps1)" > 02-doctor.txt 2>&1; echo "exit $?" >> 02-doctor.txt
node -e '
const {chromium}=require(process.argv[1]+"/node_modules/@playwright/test");(async()=>{const b=await chromium.launch({channel:"chrome"});const p=await b.newPage({viewport:{width:1360,height:850}});const bad=[],errs=[];p.on("response",r=>r.status()>=400&&bad.push(r.status()+" "+r.url()));p.on("pageerror",e=>errs.push(e.message));const t=Date.now();const r=await p.goto("http://127.0.0.1:3000",{waitUntil:"networkidle",timeout:90000});await p.screenshot({path:"home.png"});console.log("Chrome",b.version(),"HTTP",r.status(),Date.now()-t,"ms bad",JSON.stringify(bad),"page errors",JSON.stringify(errs),"|",(await p.innerText("main")).replace(/\s+/g," ").slice(0,200));await b.close()})()' "$FE" > 03-page.txt 2>&1
for x in "expressjs/express express" "romil569/RepoGuardian-Demo demo" "httpie/cli httpie"; do set -- $x; date -u +"%FT%TZ start $1"; node browser.js "$FE" . analyze "$1" "$2"; done 2>&1 | tee 04-analyze.txt
