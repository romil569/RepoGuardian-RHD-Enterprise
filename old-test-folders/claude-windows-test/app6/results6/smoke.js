// node smoke.js <frontend dir> <out dir> home|analyze|tabs
const [,, FE, OUT, MODE] = process.argv, fs = require("fs");
const { chromium } = require(FE + "/node_modules/@playwright/test");
const API = "http://127.0.0.1:8000", sleep = ms => new Promise(r => setTimeout(r, ms));
const call = async (m, p, b) => { const t = Date.now(); try { const r = await fetch(API + p, { method: m, headers: { "Content-Type": "application/json" }, body: b && JSON.stringify(b), signal: AbortSignal.timeout(180000) }); const text = await r.text(); let j = null; try { j = JSON.parse(text); } catch {} return { status: r.status, ms: Date.now() - t, j, text }; } catch (e) { return { status: "ERR", ms: Date.now() - t, text: String(e) }; } };
async function analyze(repo) {
  const t = Date.now(), s = await call("POST", "/api/v5/repositories/analyze", { repository: repo }); let j = s.j;
  if (s.status !== 200) return console.log(repo, "start failed", s.status, s.text.slice(0, 300));
  const id = j.job_id, pollBad = [], stages = [];
  while (!["COMPLETED", "FAILED", "CANCELLED"].includes(j.status) && Date.now() - t < 900000) { await sleep(1500); const r = await call("GET", "/api/v5/jobs/" + id); if (r.status === 200) { j = r.j; if (stages.at(-1) !== j.stage) stages.push(j.stage); } else pollBad.push(r.status + " " + r.text.slice(0, 200)); }
  console.log(`${repo}: ${j.status} after ${((Date.now() - t) / 1000).toFixed(1)}s, error=${JSON.stringify(j.error)}, repo id ${j.repository?.id}, bad polls ${JSON.stringify(pollBad)}, stages ${stages.join(">")}`);
  return j.repository?.id;
}
(async () => {
  if (MODE === "analyze") {
    const demo = await analyze("romil569/RepoGuardian-Demo");
    const qs = ["What are the most important issues?", "Is it ready for a release?", "Which open pull requests are riskiest?", "Which issues are duplicates?"];
    let done = false; const out = [], pending = [], start = Date.now();
    const asker = (async () => { for (let i = 0; !done; i++) { const at = Date.now() - start, q = qs[i % qs.length]; pending.push(call("POST", "/api/rhd/query", { repository_id: demo, question: q }).then(r => out.push({ at, q, status: r.status, ms: r.ms, intent: r.j?.intent, answered: !!r.j?.answer, body: r.status === 200 ? undefined : r.text.slice(0, 300) }))); await sleep(3000); } })();
    await analyze("httpie/cli"); done = true; await asker; await Promise.all(pending);
    fs.writeFileSync(OUT + "/asks.json", JSON.stringify(out, null, 1));
    const n = f => out.filter(f).length, sl = out.reduce((a, c) => c.ms > a.ms ? c : a);
    console.log(`asked ${out.length}, answered ${n(o => o.status === 200 && o.answered)}, 5xx ${n(o => o.status >= 500)}, locked ${n(o => /locked/i.test(o.body || ""))}, 429 ${n(o => o.status === 429)}, no response ${n(o => o.status === "ERR")}, other ${n(o => o.status !== 200 && o.status !== 429 && !(o.status >= 500) && o.status !== "ERR")}; slowest ${sl.ms}ms at ${(sl.at / 1000).toFixed(0)}s (${sl.q}); median ${out.map(o => o.ms).sort((a, b) => a - b)[out.length >> 1]}ms`);
    return;
  }
  const b = await chromium.launch({ channel: "chrome" }), ctx = await b.newContext({ viewport: { width: 1360, height: 850 } }), page = await ctx.newPage();
  let bad = [], errs = [], n = 0; page.on("response", r => { n++; if (r.status() >= 400) bad.push(r.status() + " " + r.url()); }); page.on("pageerror", e => errs.push(e.message));
  const settle = async () => { await page.waitForLoadState("networkidle", { timeout: 60000 }).catch(() => {}); await page.waitForFunction(() => !document.querySelector('[aria-label="Loading"]'), null, { timeout: 60000 }); };
  const report = w => { console.log(`${w}: responses ${n}, 403s ${bad.filter(x => x.startsWith("403")).length}, bad ${JSON.stringify(bad)}, page errors ${JSON.stringify(errs)}`); bad = []; errs = []; n = 0; };
  if (MODE === "home") { const t = Date.now(), r = await page.goto("http://127.0.0.1:3000", { waitUntil: "load", timeout: 90000 }); await settle(); console.log("Chrome", b.version(), "HTTP", r.status(), "settled", Date.now() - t, "ms |", (await page.innerText("main")).replace(/\s+/g, " ").slice(0, 200)); await page.screenshot({ path: OUT + "/home.png" }); report("home"); }
  if (MODE === "tabs") {
    const repos = (await call("GET", "/api/repositories")).j, id = repos.find(r => r.full_name === "httpie/cli").id;
    await page.goto("http://127.0.0.1:3000", { waitUntil: "load" }); await page.evaluate(i => localStorage.setItem("rg-repository", String(i)), id);
    for (const p of ["issues", "pull-requests"]) { await page.goto("http://127.0.0.1:3000/" + p, { waitUntil: "load", timeout: 90000 }); await page.getByText(/^Open \d+$/).first().waitFor({ timeout: 60000 }); await settle(); console.log(p, "|", await page.getByText(/^Open \d+$/).first().innerText(), "| shows httpie/cli:", (await page.innerText("body")).includes("httpie/cli")); await page.screenshot({ path: `${OUT}/${p}.png` }); }
    report("tabs");
  }
  await b.close();
})().catch(e => { console.log("SCRIPT ERROR", e.message); process.exit(1); });
