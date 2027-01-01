// Analyses the demo repository, then makes the app's own copy (the call behind "Get a copy for HDR").
const api="http://127.0.0.1:8000", j=async(p,o)=>{const x=await fetch(api+p,o);return{s:x.status,b:await x.json()}};
const t0=Date.now(), at=()=>((Date.now()-t0)/1000).toFixed(1)+"s";
let p=await j("/api/v5/repositories/analyze",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({repository:"romil569/RepoGuardian-Demo"})});
console.log(at(),"analyze",p.s); let b=p.b;
while(p.s===200&&Date.now()-t0<50000&&!["COMPLETED","FAILED"].includes(String(b.status).toUpperCase())){await new Promise(f=>setTimeout(f,500));b=(await j("/api/v5/jobs/"+b.job_id)).b}
console.log(at(),"status",b.status,b.stage,b.error??"");
const repo=(await j("/api/repositories")).b.find(r=>r.full_name.toLowerCase()==="romil569/repoguardian-demo"); console.log("repo",repo?.id,repo?.full_name);
const path=`/api/repositories/${repo.id}/hdr`; const before=(await j(path+"/setup")).b;
console.log("offered before",before.clones,"suggestion",before.suggestions,"models",before.models.map(m=>m.name));
console.log("clone",await j(path+"/clone",{method:"POST"})); console.log(at(),"offered after",(await j(path+"/setup")).b.clones);
