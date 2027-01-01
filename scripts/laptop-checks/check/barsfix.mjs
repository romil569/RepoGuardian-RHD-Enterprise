import { createRequire } from "node:module"; import path from "node:path";
const { chromium } = createRequire(path.resolve("frontend/x.js"))("@playwright/test");
const b=await chromium.launch({channel:"chrome",headless:true});
const tall=()=>document.documentElement.scrollHeight-document.documentElement.clientHeight;
await Promise.all([[390,844],[1366,768]].map(async([width,height])=>{const p=await b.newPage({viewport:{width,height}});for(const at of ["/","/releases","/fixes"]){await p.goto("http://127.0.0.1:3000"+at);await p.waitForTimeout(1200);const before=await p.evaluate(tall);await p.addStyleTag({content:"#main{position:relative}"});await p.waitForTimeout(150);console.log(width,at,"too tall before:",before,"px, with position relative on main:",await p.evaluate(tall),"px");}}));await b.close();
