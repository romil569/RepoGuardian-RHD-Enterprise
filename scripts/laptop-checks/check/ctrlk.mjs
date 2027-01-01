import { createRequire } from "node:module"; import path from "node:path";
const { chromium } = createRequire(path.resolve("frontend/x.js"))("@playwright/test");
const b=await chromium.launch({channel:"chrome",headless:false});
await Promise.all([0,30,100,300,1000].map(async(wait)=>{const c=await b.newContext({viewport:{width:1366,height:768}}),p=await c.newPage(),s=p.getByRole("combobox"); let opened=0,reopened=0,third=0; const N=6, focus=[];
 for(let i=0;i<N;i++){await p.goto("http://127.0.0.1:3000/");await p.locator("main").getByRole("status",{name:"Loading"}).waitFor({state:"detached"}).catch(()=>{});await p.waitForTimeout(500);
  await p.keyboard.press("Control+k"); try{await s.waitFor({timeout:2000});opened++}catch{continue} for(const k of ["ArrowDown","ArrowDown","ArrowUp","Escape"]) await s.press(k); await s.waitFor({state:"detached",timeout:3000}); await p.waitForTimeout(wait);
  focus.push(await p.evaluate(()=>document.activeElement?.tagName+":"+(document.activeElement?.getAttribute("aria-label")??"")));
  await p.keyboard.press("Control+k"); try{await s.waitFor({timeout:2000});reopened++}catch{ await p.keyboard.press("Control+k"); try{await s.waitFor({timeout:2000});third++}catch{} } }
 console.log(`pause ${wait} ms: opened ${opened}/${N}, opened again after Escape ${reopened}/${N}, only on a further press ${third}; focus after Escape: ${[...new Set(focus)]}`);}));
await b.close();
