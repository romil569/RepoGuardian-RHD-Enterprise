import { createRequire } from "node:module"; import path from "node:path";
const { chromium, expect } = createRequire(path.resolve("frontend/x.js"))("@playwright/test");
const b=await chromium.launch({channel:"chrome",headless:false}), t=expect.configure({timeout:3000});
const log=()=>{window.ev=[];const add=(x)=>window.ev.push(`${x}@${performance.now().toFixed(1)}`);addEventListener("keydown",e=>add(e.ctrlKey?"ctrl+"+e.key:e.key),true);document.addEventListener("close",()=>add("dialog-close-event"),true);};
let tries=0,lost=[];
await Promise.all([1,2,3,4].map(async()=>{const c=await b.newContext({viewport:{width:1366,height:768}}),p=await c.newPage(),s=p.getByRole("combobox");await p.addInitScript(log);
 for(let i=0;i<15;i++){await p.goto("http://127.0.0.1:3000/");await t(p.locator("main").getByRole("status",{name:"Loading"})).toHaveCount(0);await p.keyboard.press("Control+k");await t(s).toBeFocused().catch(()=>{});if(!(await s.count())){lost.push("FIRST press lost: "+(await p.evaluate(()=>window.ev.join(" "))));continue}
  await s.press("ArrowDown");await s.press("ArrowDown");await s.press("ArrowUp");await s.press("Escape");await t(s).toHaveCount(0);await p.keyboard.press("Control+k");tries++;try{await s.waitFor({timeout:1500})}catch{lost.push(await p.evaluate(()=>window.ev.slice(-4).join(" ")))}}}));
console.log(`exact steps: ${tries} tries, ${lost.length} lost`);lost.slice(0,6).forEach(x=>console.log("  ",x));
// The same two key presses without any gap, sent as real input
const c=await b.newContext(),p=await c.newPage(),s=p.getByRole("combobox"),cdp=await c.newCDPSession(p);await p.addInitScript(log);let bad=0,example="";const N=20;
const key=(type,key,code,vk,modifiers=0)=>cdp.send("Input.dispatchKeyEvent",{type,key,code,windowsVirtualKeyCode:vk,modifiers});
for(let i=0;i<N;i++){await p.goto("http://127.0.0.1:3000/");await p.waitForTimeout(600);await p.keyboard.press("Control+k");await s.waitFor();await Promise.all([key("rawKeyDown","Escape","Escape",27),key("keyUp","Escape","Escape",27),key("rawKeyDown","k","KeyK",75,2),key("keyUp","k","KeyK",75,2)]);await p.waitForTimeout(500);if(!(await s.isVisible())){bad++;example=await p.evaluate(()=>window.ev.slice(-3).join(" "))}}
console.log(`Escape and Ctrl+K with no gap: lost ${bad}/${N} ${example}`);await b.close();
