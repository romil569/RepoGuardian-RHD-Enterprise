import { createRequire } from "node:module"; import path from "node:path";
const { chromium } = createRequire(path.resolve("frontend/x.js"))("@playwright/test");
const PAGES=["/","/chat","/issues","/pull-requests","/releases","/architecture","/brief","/history","/fixes","/review-queue","/audit-log","/repositories","/settings"], b=await chromium.launch({channel:"chrome",headless:false});
await Promise.all([[390,844],[820,1180],[1920,1080]].map(async([width,height])=>{const c=await b.newContext({viewport:{width,height}}),p=await c.newPage(),bad=[]; for(const at of PAGES){await p.goto("http://127.0.0.1:3000"+at);await p.waitForTimeout(1200);const m=await p.evaluate(()=>{const d=document.documentElement;scrollTo(500,0);const x=scrollX;scrollTo(0,0);return{over:d.scrollWidth-d.clientWidth,x}}); if(m.over>0||m.x)bad.push(`${at} ${JSON.stringify(m)}`);} console.log(`${width}: 13 pages measured, really wider than the window: ${bad.length?bad.join(", "):"none"}`);}));
await b.close();
