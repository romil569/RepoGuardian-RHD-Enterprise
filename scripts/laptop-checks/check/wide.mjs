import { createRequire } from "node:module"; import path from "node:path";
const { chromium } = createRequire(path.resolve("frontend/x.js"))("@playwright/test");
const web="http://127.0.0.1:3000", b=await chromium.launch({channel:"chrome",headless:false});
const measure=()=>{const w=innerWidth, bad=[...document.querySelectorAll("body *")].filter(e=>{const r=e.getBoundingClientRect();return r.width&&r.right>w+0.5}).slice(0,12).map(e=>{const r=e.getBoundingClientRect();return `${e.tagName}.${String(e.getAttribute("class")).slice(0,110)} [${Math.round(r.left)}..${Math.round(r.right)}] "${(e.textContent||"").trim().slice(0,40)}"`});
 scrollTo(200,0); const moved=scrollX; scrollTo(0,0); return {over:document.documentElement.scrollWidth-w, inner:w, client:document.documentElement.clientWidth, moved, ox:getComputedStyle(document.documentElement).overflowX+"/"+getComputedStyle(document.body).overflowX, bad}};
await Promise.all([[390,844],[820,1180],[1366,768],[1920,1080]].map(async([width,height])=>{const c=await b.newContext({viewport:{width,height}}),p=await c.newPage(); let s="";
 for(const at of ["/","/releases","/issues"]){await p.goto(web+at); for(const wait of [0,600,2500]){await p.waitForTimeout(wait);const m=await p.evaluate(measure); s+=`${width} ${at} +${wait}ms over=${m.over} inner=${m.inner} client=${m.client} really scrolls=${m.moved} overflow-x=${m.ox}\n`; if(wait===2500&&m.over>0) s+=m.bad.map(x=>"     "+x).join("\n")+"\n";}
 await p.screenshot({path:`claude-final/check/wide-${width}-${at.replace("/","")||"overview"}.png`});} console.log(s);}));
await b.close();
