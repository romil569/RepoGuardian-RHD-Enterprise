import { createRequire } from "node:module"; import path from "node:path";
const { chromium }=createRequire(path.resolve("fresh/frontend/x.js"))("@playwright/test");
const b=await chromium.launch({channel:"chrome",headless:true}),p=await b.newPage();const hdr=new Set();p.on("request",r=>{const m=r.url().match(/repositories\/(\d+)\//);if(m)hdr.add(m[1])});
await p.goto("http://127.0.0.1:3000");await p.locator("h1").first().waitFor();await p.waitForLoadState("networkidle").catch(()=>{});console.log("home:",await p.locator("h1").first().innerText());
await p.goto("http://127.0.0.1:3000/fixes");await p.waitForLoadState("networkidle").catch(()=>{});console.log("repository ids asked for:",[...hdr]);await b.close();
