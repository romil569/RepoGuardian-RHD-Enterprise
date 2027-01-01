import { createRequire } from "node:module"; import path from "node:path";
const { chromium } = createRequire(path.resolve("frontend/x.js"))("@playwright/test");
const cors={"Access-Control-Allow-Origin":"*"}, b=await chromium.launch({channel:"chrome",headless:false}), p=await b.newPage();
const real=await (await fetch("http://127.0.0.1:8000/api/system/status")).json(); console.log("API says demo_repository =", real.demo_repository);
for (const demo of [null,"romil569/RepoGuardian-Demo"]) { await p.route("**/api/repositories",r=>r.fulfill({json:[],headers:cors})); await p.route("**/api/system/status",r=>r.fulfill({json:{...real,demo_repository:demo},headers:cors}));
 await p.goto("http://127.0.0.1:3000"); await p.waitForTimeout(1500); console.log("with", demo, "-> sample buttons:", await p.getByRole("button",{name:/Use the sample repository/}).count(), "| heading:", await p.locator("h1").first().innerText()); await p.screenshot({path:`claude-final/check/welcome-${demo?"set":"empty"}.png`}); await p.unrouteAll(); }
await b.close();
