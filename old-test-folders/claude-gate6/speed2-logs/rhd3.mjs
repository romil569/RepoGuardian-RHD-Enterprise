// Same method as rhd.mjs (200 ms polls), plus seconds until the issues stage is done.
import { writeFileSync } from "node:fs";
const api="http://127.0.0.1:8000", out=[], t=()=>performance.now()/1000, r=(x)=>+x.toFixed(2);
const name=process.argv[2], repos=process.argv.slice(3);
const j=async(p,o)=>{const a=t(),x=await fetch(api+p,o);const text=await x.text();let b;try{b=JSON.parse(text)}catch{b=text.slice(0,200)}return{s:x.status,b,d:t()-a}};
const wait=(ms)=>new Promise(f=>setTimeout(f,ms));
const run=async(repo,kind)=>{const t0=t(),e={repo,kind,stages:[],slowestPoll:0};
 const p=await j("/api/v5/repositories/analyze",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({repository:repo})});
 e.post=r(p.d);e.postStatus=p.s;if(p.s!==200){e.error=p.b;out.push(e);console.log(JSON.stringify(e));return e}
 const id=p.b.job_id;let last=null,at=t0,b=p.b;
 while(t()-t0<300){const q=await j("/api/v5/jobs/"+id);b=q.b;e.slowestPoll=Math.max(e.slowestPoll,r(q.d));const st=b.stage;
  if(st!==last){if(last)e.stages.push([last,r(t()-at)]);last=st;at=t()}
  if(e.issuesDone===undefined&&!["CONNECT","SYNC_ISSUES"].includes(st)){e.issuesDone=r(t()-t0);const rid=b.repository?.id??b.repository_id;if(rid){const i=await j(`/api/repositories/${rid}/issues`);e.issuesListed=Array.isArray(i.b)?i.b.length:i.s;e.issuesCall=r(i.d)}}
  if(["COMPLETED","FAILED"].includes(String(b.status).toUpperCase()))break;await wait(200)}
 e.total=r(t()-t0);e.final=b.status;e.error=b.error||undefined;e.repoId=b.repository?.id??b.repository_id;e.results=b.stage_results;out.push(e);console.log(JSON.stringify(e));return e};
console.log("already connected:",(await j("/api/repositories")).b?.map?.(x=>x.full_name));
for(const repo of repos){await run(repo,"new");await run(repo,"refresh 1");await run(repo,"refresh 2")}
writeFileSync(`claude-gate6/speed/${name}.json`,JSON.stringify(out,null,1));
