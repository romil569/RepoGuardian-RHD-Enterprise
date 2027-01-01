// node browser.js <frontend dir> <out dir> pages|analyze <repo> <tag>|loads <repo>
const [,, FE, OUT, MODE, REPO, TAG] = process.argv;
const { chromium } = require(FE + "/node_modules/@playwright/test"), fs = require("fs");
const sleep = ms => new Promise(r => setTimeout(r, ms));
function watch(page) {
  const w = { bad: [], errs: [], cons: [], next: 0, api: [], start: Date.now() };
  page.on("response", r => { const u = new URL(r.url()); if (u.pathname.startsWith("/_next/")) w.next++; if (r.status() >= 400) w.bad.push(r.status() + " " + u.host + u.pathname); });
  page.on("requestfailed", r => { const u = new URL(r.url()); w.bad.push("failed " + u.host + u.pathname + " " + (r.failure()?.errorText)); });
  page.on("requestfinished", r => { const u = new URL(r.url()); if (u.port === "8000") w.api.push({ path: u.pathname, ms: Math.round(r.timing().responseEnd), at: Date.now() - w.start }); });
  page.on("pageerror", e => w.errs.push(e.message.slice(0, 200)));
  page.on("console", m => m.type() === "error" && w.cons.push(m.text().slice(0, 250)));
  return w;
}
async function settled(page, w, limit = 180000) {
  const t = Date.now();
  while (Date.now() - t < limit) {
    if (await page.locator('[aria-label="Loading"]').count() === 0 && w.api.length && Date.now() - w.start - Math.max(...w.api.map(a => a.at)) > 1500) return true;
    await sleep(100);
  }
  return false;
}
(async () => {
  const b = await chromium.launch({ channel: "chrome" }); console.log("Chrome", b.version(), new Date().toISOString());
  if (MODE === "pages") for (const host of ["127.0.0.1", "localhost"]) {
    const ctx = await b.newContext({ viewport: { width: 1360, height: 850 } }), page = await ctx.newPage(), w = watch(page);
    const step = async (n, f) => { try { console.log(`${host} ${n}: ${await f()}`); } catch (e) { console.log(`${host} ${n}: FAILED ${e.message.split("\n")[0]}`); } };
    await step("open", async () => { const r = await page.goto(`http://${host}:3000`, { waitUntil: "load", timeout: 90000 }); const s = await settled(page, w, 60000); return `HTTP ${r.status()}, load+data ${Date.now() - w.start}ms, finished=${s}`; });
    await page.screenshot({ path: `${OUT}/page-${host}${TAG || ""}.png` });
    await step("text", async () => (await page.innerText("main")).replace(/\s+/g, " ").slice(0, 250));
    await step("click Settings", async () => { await page.getByRole("link", { name: "Settings" }).first().click(); await page.waitForURL("**/settings", { timeout: 60000 }); await page.getByRole("heading", { name: "Settings", level: 1 }).waitFor({ timeout: 60000 }); return page.url(); });
    await page.screenshot({ path: `${OUT}/settings-${host}${TAG || ""}.png` });
    await step("click Issues", async () => { await page.getByRole("link", { name: /^Issues/ }).first().click(); await page.waitForURL("**/issues", { timeout: 60000 }); await page.waitForTimeout(3000); return page.url() + " | " + (await page.innerText("main")).replace(/\s+/g, " ").slice(0, 160); });
    await page.screenshot({ path: `${OUT}/issues-${host}${TAG || ""}.png` });
    for (const t of ["Dark", "Light"]) await step("theme " + t, async () => { await page.getByRole("button", { name: "Theme", exact: true }).click(); await page.getByRole("button", { name: t, exact: true }).click(); await page.waitForTimeout(400); const s = await page.evaluate(() => [document.documentElement.className, document.documentElement.dataset.theme, getComputedStyle(document.body).backgroundColor].join("|")); if (t === "Dark") await page.screenshot({ path: `${OUT}/dark-${host}${TAG || ""}.png` }); return s; });
    console.log(`${host} /_next/ responses=${w.next}, 403=${w.bad.filter(x => x.startsWith("403")).length}, bad=${JSON.stringify([...new Set(w.bad)])}, page errors=${JSON.stringify(w.errs)}, console errors=${JSON.stringify([...new Set(w.cons)])}`);
    await ctx.close();
  }
  if (MODE === "analyze") {
    const page = await (await b.newContext({ viewport: { width: 1360, height: 850 } })).newPage(), w = watch(page); let last = null, jobId = null;
    page.on("response", async r => { if (r.url().includes("/analyze") || r.url().includes("/jobs/")) try { last = await r.json(); } catch {} });
    await page.goto("http://127.0.0.1:3000/repositories", { waitUntil: "load" }); await settled(page, w, 60000);
    await page.getByRole("button", { name: /^Connect (a )?repository$/ }).last().click();
    await page.getByRole("dialog").getByLabel("GitHub repository").fill(REPO);
    const health = []; let done = false, state = "timeout"; const t = Date.now();
    const poll = (async () => { while (!done) { const s = Date.now(); let ok, e = ""; try { ok = (await fetch("http://127.0.0.1:8000/health", { signal: AbortSignal.timeout(60000) })).status; } catch (x) { ok = "ERR"; e = x.name; } health.push({ at: s - t, ms: Date.now() - s, ok, e }); await sleep(Math.max(0, 5000 - (Date.now() - s))); } })();
    await page.getByRole("dialog").getByRole("button", { name: "Connect and analyze" }).click();
    let shot = false;
    while (Date.now() - t < 1500000) {
      const x = await page.locator('section[aria-label="Analysis progress"]').innerText({ timeout: 1000 }).catch(() => "");
      if (/Finished analyzing/.test(x)) { state = "finished"; break; } if (/stopped/.test(x)) { state = "failed: " + x; break; }
      if (!shot && Date.now() - t > 6000) { shot = true; await page.screenshot({ path: `${OUT}/analyzing-${TAG}.png` }); }
      await sleep(200);
    }
    const ms = Date.now() - t; done = true; await poll;
    fs.writeFileSync(`${OUT}/job-${TAG}.json`, JSON.stringify(last, null, 1)); fs.writeFileSync(`${OUT}/health-poll-${TAG}.json`, JSON.stringify(health, null, 1));
    const sl = health.reduce((a, c) => c.ms > a.ms ? c : a);
    console.log(`${REPO}: ${state} after ${(ms / 1000).toFixed(1)}s; health polls ${health.length}, not 200: ${health.filter(h => h.ok !== 200).length}, slowest ${sl.ms}ms at ${(sl.at / 1000).toFixed(0)}s; bad=${JSON.stringify([...new Set(w.bad)])} page errors=${JSON.stringify(w.errs)}`);
    await page.screenshot({ path: `${OUT}/finished-${TAG}.png` });
  }
  if (MODE === "loads") {
    const ctx = await b.newContext({ viewport: { width: 1360, height: 850 } }); let page = await ctx.newPage(), w = watch(page);
    await page.goto("http://127.0.0.1:3000/settings", { waitUntil: "load" }); await settled(page, w, 60000);
    await page.getByRole("button", { name: /^Repository: / }).click(); await page.locator("li button", { hasText: REPO }).first().click(); await page.waitForTimeout(1500); await page.close();
    for (const [n, p] of [["overview", "/"], ["issues", "/issues"]]) for (const k of [1, 2]) {
      page = await ctx.newPage(); w = watch(page); await page.goto("http://127.0.0.1:3000" + p, { waitUntil: "load" }); const loaded = Date.now() - w.start; const ok = await settled(page, w);
      console.log(`${n} load ${k}: page load ${loaded}ms, all data ${Math.max(...w.api.map(a => a.at))}ms, settled=${ok}, slowest API ${JSON.stringify(w.api.sort((x, y) => y.ms - x.ms).slice(0, 3).map(a => a.path + " " + a.ms + "ms"))}, bad=${JSON.stringify(w.bad)}`);
      await page.screenshot({ path: `${OUT}/load-${n}-${k}.png` }); await page.close();
    }
  }
  await b.close();
})().catch(e => { console.log("SCRIPT ERROR", e.message); process.exit(1); });
