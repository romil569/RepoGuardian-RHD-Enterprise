// By hand checks at 390 px: tapping a bar does not make the page jump; Ctrl+K right after Escape, 20 times.
import { createRequire } from "node:module"; import path from "node:path"; import { mkdirSync } from "node:fs";
const [, , front, out] = process.argv, { chromium } = createRequire(path.join(path.resolve(front), "x.js"))("@playwright/test"); mkdirSync(out, { recursive: true });
const web = "http://127.0.0.1:3000", b = await chromium.launch({ channel: "chrome", headless: false });
const id = (await (await fetch("http://127.0.0.1:8000/api/repositories")).json())[0].id;
const c = await b.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true }), p = await c.newPage(); p.setDefaultTimeout(12000);
await p.goto(web); await p.evaluate((i) => localStorage.setItem("rg-repository", String(i)), id); await p.goto(web);
const region = p.getByRole("region", { name: "Issues per week" }), bars = region.locator("figure button"); await bars.first().waitFor(); await region.scrollIntoViewIfNeeded(); await p.waitForTimeout(600);
const at = () => p.evaluate(() => { const r = [...document.querySelectorAll("figure button")][0].getBoundingClientRect(); return [Math.round(scrollY), Math.round(r.top * 10) / 10, document.documentElement.scrollHeight]; });
const zero = await at(); let moved = 0; const n = await bars.count();
for (let i = 0; i < n; i++) { await bars.nth(i).tap(); await p.waitForTimeout(80); const now = await at(); if (String(now) !== String(zero)) { moved++; console.log("moved at bar", i, zero, now); } }
console.log(moved ? "FAIL" : "PASS", `390 px: ${n} bars tapped, ${moved} jumps, [scrollY, top of the bars, page height] = ${zero}; text: ${await region.locator("p[aria-live]").innerText()}`); await p.screenshot({ path: path.join(out, "bars-390.png") });
for (const size of [{ width: 390, height: 844 }, { width: 1366, height: 768 }]) { const q = await b.newPage({ viewport: size }); await q.goto(web); await q.locator("h1").first().waitFor(); await q.waitForTimeout(800); let lost = 0; const s = q.getByRole("combobox");
  for (let i = 0; i < 20; i++) { await q.keyboard.press("Control+k"); try { await s.waitFor({ timeout: 2000 }); } catch { lost++; continue; } await q.keyboard.press("Escape"); await q.keyboard.press("Control+k"); await q.waitForTimeout(250); if (!(await s.isVisible())) lost++; else await q.keyboard.press("Escape"); await q.waitForTimeout(100); }
  console.log(lost ? "FAIL" : "PASS", `${size.width} px: Ctrl+K right after Escape, 20 times, ${lost} lost`); }
await b.close();
