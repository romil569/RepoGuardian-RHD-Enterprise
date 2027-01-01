// RHD baseline: one repository at a time, first analysis then refresh.
import { writeFileSync } from "node:fs";
const api="http://127.0.0.1:8000", out=[], t=()=>performance.now()/1000, r=(x)=>+x.toFixed(2);
const j=async(p,o)=>{const a=t(),x=await fetch(api+p,o);const text=await x.text();let b;try{b=JSON.parse(text)}catch{b=text.slice(0,200)}return{s:x.status,b,d:t()-a}};
const wait=(ms)=>new Promise(f=>setTimeout(f,ms));
const run=async(repo,kind)=>{const t0=t(),e={repo,kind,stages:[],slowestPoll:0};
 const p=await j("/api/v5/repositories/analyze",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({repository:repo})});
 e.post=r(p.d);e.postStatus=p.s;if(p.s!==200){e.error=p.b;out.push(e);return e}
 const id=p.b.job_id;let last=null,at=t0,b=p.b;
 while(t()-t0<180){const q=await j("/api/v5/jobs/"+id);b=q.b;e.slowestPoll=Math.max(e.slowestPoll,r(q.d));const st=b.stage+"/"+b.status;
  if(st!==last){if(last)e.stages.push([last,r(t()-at)]);last=st;at=t()}
  if(b.repository&&e.firstRepoRow===undefined)e.firstRepoRow=r(t()-t0);
  if(b.repository&&e.overviewData===undefined){const o=await j(`/api/repositories/${b.repository.id}/report`);if(o.s===200)e.overviewData=r(t()-t0)}
  if(["COMPLETED","FAILED"].includes(String(b.status).toUpperCase()))break;await wait(200)}
 e.total=r(t()-t0);e.final=b.status;e.error=b.error||undefined;e.repoId=b.repository?.id;out.push(e);console.log(JSON.stringify(e));return e};
for(const repo of ["romil569/RepoGuardian-Demo","pallets/click","psf/requests"]){if(!repo.startsWith("romil"))await run(repo,"new");await run(repo,"refresh")}
writeFileSync("speed/rhd.json",JSON.stringify(out,null,1));
