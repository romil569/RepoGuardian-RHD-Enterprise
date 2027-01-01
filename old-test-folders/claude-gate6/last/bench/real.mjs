// One real run: real GitHub data (read only), real Ollama, real clone, real tests, real local commits.
// node real.mjs <frontend folder> <out folder> <chrome|msedge> [nofix]
import { createRequire } from "node:module";
import { execFileSync } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";
const [, , front, out, channel, nofix] = process.argv;
const { chromium } = createRequire(path.join(path.resolve(front), "x.js"))("@playwright/test");
const REPO = "romil569/RepoGuardian-Demo", api = "http://127.0.0.1:8000", web = "http://127.0.0.1:3000";
mkdirSync(out, { recursive: true });
const facts = { channel, started: new Date().toISOString(), steps: [], errors: [], hosts: [], shots: [] };
const t0 = Date.now(), log = (name, value = "") => { facts.steps.push({ at: Math.round((Date.now() - t0) / 1000), name, value }); console.log(Math.round((Date.now() - t0) / 1000) + "s", name, typeof value === "string" ? value : JSON.stringify(value)); };
const get = async (p) => (await fetch(api + p)).json();
const git = (clone, ...a) => execFileSync("git", a, { cwd: clone, encoding: "utf8" }).trim();
const browser = await chromium.launch({ channel, headless: false });
const p = await browser.newPage({ viewport: { width: 1366, height: 768 } });
const hosts = new Set(); p.on("request", (r) => { const u = new URL(r.url()); if (u.protocol.startsWith("http")) hosts.add(u.host); });
p.on("console", (m) => { if (m.type() === "error") facts.errors.push(m.text().slice(0, 300)); }); p.on("pageerror", (e) => facts.errors.push("PAGE " + e.message.slice(0, 300)));
let n = 0; const shot = async (name) => { const f = `${String(++n).padStart(2, "0")}-${name}.png`; await p.screenshot({ path: path.join(out, f) }); facts.shots.push(f); };
const fps = () => p.evaluate(() => new Promise((done) => { const at = []; const step = (t) => { at.push(t); if (t - at[0] < 4000) requestAnimationFrame(step); else { const gaps = at.slice(1).map((v, i) => v - at[i]).sort((a, b) => a - b); done({ fps: +(gaps.length / ((at.at(-1) - at[0]) / 1000)).toFixed(1), slowest1percent_ms: +gaps[Math.floor(gaps.length * .99)].toFixed(1) }); } }; requestAnimationFrame(step); }));
const title = () => p.locator(".work-title").first().innerText().catch(() => "");
const key = p.locator(".key.is-approve");
try {
  await p.goto(web); await p.waitForTimeout(3000); await shot("start");
  let repo = (await get("/api/repositories")).find((r) => r.full_name.toLowerCase() === REPO.toLowerCase());
  if (!repo) {
    await p.getByRole("textbox").first().fill(REPO); await p.keyboard.press("Enter"); log("analysis started from the welcome page");
    for (let i = 0; i < 120 && !repo; i++) { await p.waitForTimeout(2000); repo = (await get("/api/repositories")).find((r) => r.full_name.toLowerCase() === REPO.toLowerCase() && (r.last_synced_at || r.synced_at || r.health_score !== undefined)); }
    await p.waitForTimeout(8000);
  }
  if (!repo) throw new Error("the analysis did not finish"); log("repository is ready", repo.full_name);
  await p.evaluate((id) => localStorage.setItem("rg-repository", String(id)), repo.id); // never another repository that is open in the app
  await p.goto(web); await p.waitForTimeout(4000); await shot("overview");
  log("session after a report (must be null)", await get(`/api/repositories/${repo.id}/hdr/session`));
  await p.goto(web + "/fixes"); await p.getByRole("button", { name: "Connect HDR" }).waitFor({ timeout: 60000 }); await shot("fixes");
  const setup = await get(`/api/repositories/${repo.id}/hdr/setup`); log("this computer", { memory: setup.memory, graphics: setup.graphics, ollama: setup.ollama, suggestion: setup.suggestions.fast.model, clones: setup.clones });
  const copy = p.getByRole("button", { name: "Get a copy for HDR" });
  if (await copy.isVisible()) { await copy.click(); await copy.waitFor({ state: "hidden", timeout: 90000 }); log("a copy for HDR was made"); }
  const clones = (await get(`/api/repositories/${repo.id}/hdr/setup`)).clones, clone = clones.find((c) => c.includes("claude-gate6")) ?? clones[0];
  const list = p.getByLabel("Copies found on this computer"); if (await list.count()) await list.selectOption(clone); log("clone", clone);
  const start = [git(clone, "rev-parse", "HEAD"), git(clone, "status", "--porcelain"), git(clone, "branch", "--list")].join("|");
  await p.getByRole("button", { name: "Connect HDR" }).click(); const c0 = Date.now(); await p.waitForTimeout(800); await shot("connecting");
  await p.locator(".hdr-stage.is-deck").waitFor({ timeout: 300000 }); log("the Deck opened after", `${((Date.now() - c0) / 1000).toFixed(1)} s`); await shot("reading");
  log("frames while HDR reads", await fps());
  await p.locator(".work-title", { hasText: "Choose what" }).or(p.locator(".status", { hasText: /choice|Nothing/ })).first().waitFor({ timeout: 1200000 }); log("plan ready after (from Connect)", `${((Date.now() - c0) / 1000).toFixed(1)} s`); await p.waitForTimeout(800); await shot("plan"); log("frames at the plan", await fps());
  let s = await get(`/api/repositories/${repo.id}/hdr/session`); writeFileSync(path.join(out, "plan.json"), JSON.stringify(s, null, 1));
  log("sorted", s.findings.map((f) => `${f.id} ${f.category} ${f.file ?? ""} ${f.title}`));
  await p.getByRole("button", { name: "Disconnect" }).click(); await p.locator(".hdr-stage").waitFor({ state: "detached" }); await shot("disconnected");
  log("rejecting the plan changed nothing", String(start === [git(clone, "rev-parse", "HEAD"), git(clone, "status", "--porcelain"), git(clone, "branch", "--list")].join("|")));
  if (!nofix && s.findings.some((f) => f.category === "FIXABLE")) {
    await p.getByRole("button", { name: "Connect HDR" }).click(); await p.locator(".work-title", { hasText: "Choose what" }).waitFor({ timeout: 1200000 });
    for (const box of await p.locator(".finds input").all()) if (!(await box.isChecked()) && await box.isEnabled()) { await box.focus(); await p.keyboard.press("Space"); }
    const consent = p.locator(".consent input"); if (await consent.count()) { await consent.focus(); await p.keyboard.press("Space"); }
    await key.click(); log("approved the plan"); const f0 = Date.now(); let last = "";
    while (Date.now() - f0 < 3600000) {
      s = await get(`/api/repositories/${repo.id}/hdr/session`); const now = `${s.phase} ${s.at ?? ""}`;
      if (now !== last) { last = now; log("phase", `${((Date.now() - f0) / 1000).toFixed(0)} s after approve, ${s.speed} ${s.phase}: ${(await title()).replace(/\s+/g, " ")}`); }
      if (s.phase === "commit") { await p.waitForTimeout(1200); await shot("commit"); writeFileSync(path.join(out, `commit-${n}.json`), JSON.stringify(s, null, 1)); await key.click(); await p.waitForTimeout(1500); }
      else if (s.phase === "gaveup" || s.phase === "stopped") { await p.waitForTimeout(800); await shot("notfixed"); await key.click(); await p.waitForTimeout(1500); }
      else if (s.phase === "report") break;
      await p.waitForTimeout(1000);
    }
    await p.waitForTimeout(1500); await shot("report"); s = await get(`/api/repositories/${repo.id}/hdr/session`); writeFileSync(path.join(out, "end.json"), JSON.stringify(s, null, 1));
    log("result", s.findings.filter((f) => f.status && f.status !== "PLANNED").map((f) => ({ id: f.id, status: f.status, branch: f.branch, commit: f.commit, why: f.stopped_because })));
    const undo = p.locator(".key.is-undo");
    if (await undo.isEnabled()) {
      const before = git(clone, "branch", "--list", "hdr/*"); await undo.click(); await p.locator(".work-title", { hasText: "Undone" }).waitFor(); await shot("undone"); const during = git(clone, "branch", "--list", "hdr/*");
      await p.getByRole("button", { name: "Put this fix back" }).click(); await p.waitForTimeout(3000); log("undo and put back", { before, during, after: git(clone, "branch", "--list", "hdr/*") });
    }
    const report = await fetch(`${api}/api/repositories/${repo.id}/hdr/report.md`); writeFileSync(path.join(out, "report.md"), await report.text()); log("fix report", String(report.status));
    log("clone at the end", { head: git(clone, "rev-parse", "--abbrev-ref", "HEAD"), status: git(clone, "status", "--porcelain"), sameHead: start.startsWith(git(clone, "rev-parse", "HEAD")), remoteBranches: git(clone, "branch", "-r") });
    await p.getByRole("button", { name: "Disconnect" }).click(); await p.locator(".hdr-stage").waitFor({ state: "detached" });
  }
  await p.goto(web + "/audit-log"); await p.waitForTimeout(3000); await shot("audit");
  log("done");
} catch (e) { facts.errors.push("SCRIPT " + String(e).slice(0, 600)); console.log("SCRIPT ERROR", e); await shot("error").catch(() => {}); }
facts.hosts = [...hosts]; writeFileSync(path.join(out, "facts.json"), JSON.stringify(facts, null, 1)); console.log("hosts", facts.hosts, "errors", facts.errors); await browser.close();
