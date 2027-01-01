// Opens the web page while a first analysis runs, and waits for "First results" with issues.
import { createRequire } from "node:module"; import path from "node:path";
const { chromium }=createRequire(path.resolve("claude-gate6/speed1/app/frontend/x.js"))("@playwright/test");
const repo=process.argv[2], shot="claude-gate6/speed/first-results.png";
const b=await chromium.launch({channel:"chrome",headless:true}),p=await b.newPage({viewport:{width:1366,height:900},deviceScaleFactor:2});
const errors=[];p.on("pageerror",e=>errors.push(String(e).slice(0,200)));p.on("console",m=>{if(m.type()==="error")errors.push(m.text().slice(0,200))});
const t0=Date.now(),s=()=>((Date.now()-t0)/1000).toFixed(1);
const x=await fetch("http://127.0.0.1:8000/api/v5/repositories/analyze",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({repository:repo})});console.log(s(),"analyze",x.status);
await p.goto("http://127.0.0.1:3000/");console.log(s(),"page open");await p.locator("h1,h2").first().waitFor();console.log(s(),"heading:",await p.locator("h1,h2").first().innerText());
try{await p.getByRole("heading",{name:"First results"}).waitFor({timeout:60000});console.log(s(),"First results shown");
 const rows=p.locator("main ul.divide-y > li");await rows.first().waitFor({timeout:20000});console.log(s(),"issues in list:",await rows.count());await p.screenshot({path:shot});
 console.log((await p.locator("main").innerText()).slice(0,900));
 await p.getByRole("heading",{name:"First results"}).waitFor({state:"hidden",timeout:120000});console.log(s(),"full page replaced it:",await p.locator("h1").first().innerText())}
catch(e){console.log(s(),"FAILED",String(e).slice(0,300));await p.screenshot({path:shot.replace(".png","-failed.png")});console.log((await p.locator("body").innerText()).slice(0,900))}
console.log("page errors:",errors);await b.close();
