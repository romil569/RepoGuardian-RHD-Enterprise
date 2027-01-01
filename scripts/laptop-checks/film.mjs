// Records the real app for the preview video. Nothing is simulated: it presses the same buttons as a user and keeps the picture that Chrome draws.
// node film.mjs <frontend folder> <out folder> [--repo=] [--web=] [--api=] [--exe=] [--finding=ISSUE-10] [--headed]
// Result: frames/*.jpg and film.json (time of each frame, scenes with captions, and the waits that may be sped up).
import { createRequire } from "node:module"; import { mkdirSync, writeFileSync } from "node:fs"; import path from "node:path";
const [, , front, out, ...flags] = process.argv, flag = (n, o) => flags.find((f) => f.startsWith(`--${n}=`))?.slice(n.length + 3) ?? o;
const { chromium } = createRequire(path.join(path.resolve(front), "x.js"))("@playwright/test");
const REPO = flag("repo", "romil569/RepoGuardian-Demo"), web = flag("web", "http://127.0.0.1:3000"), api = flag("api", "http://127.0.0.1:8000"), exe = flag("exe"), want = flag("finding", "ISSUE-10"), LONG = 420000;
mkdirSync(path.join(out, "frames"), { recursive: true });
const b = await chromium.launch(exe ? { executablePath: exe } : { channel: "chrome", headless: !flags.includes("--headed") });
const c = await b.newContext({ viewport: { width: 1536, height: 864 }, deviceScaleFactor: 1.25, acceptDownloads: true }), p = await c.newPage(); p.setDefaultTimeout(20000);
// A drawn pointer, because a recording of a page has none.
await p.addInitScript(() => { const add = () => { if (document.getElementById("film-pointer")) return; const d = document.createElement("div"); d.id = "film-pointer"; d.style.cssText = "position:fixed;left:-60px;top:-60px;width:26px;height:26px;border-radius:50%;background:rgba(20,184,166,.35);border:2px solid rgba(15,118,110,.95);z-index:2147483647;pointer-events:none;transform:translate(-50%,-50%)"; d.setAttribute("aria-hidden", "true"); document.documentElement.append(d); addEventListener("mousemove", (e) => { d.style.left = e.clientX + "px"; d.style.top = e.clientY + "px"; }, true); addEventListener("mousedown", () => { d.style.background = "rgba(20,184,166,.8)"; }, true); addEventListener("mouseup", () => { d.style.background = "rgba(20,184,166,.35)"; }, true); }; if (document.documentElement) add(); addEventListener("DOMContentLoaded", add); });
// The folder on the owner's computer is personal, so it is blurred.
await p.addInitScript(() => addEventListener("DOMContentLoaded", () => { const s = document.createElement("style"); s.textContent = '#hdr-clone, select[aria-label*="opies"], label:has(+ * select) .none, .film-blur { filter: blur(7px) !important }'; document.head.append(s); new MutationObserver(() => { for (const el of document.querySelectorAll('select, input, code, p, li, dd, span')) if (el.children.length < 6 && /[A-Z]:\\Users|\/(home|root|tmp)\//i.test(el.tagName === 'SELECT' ? [...el.options].map((o) => o.text).join() : (el.value ?? '') + (el.children.length ? '' : el.textContent))) el.classList.add('film-blur'); }).observe(document.documentElement, { childList: true, subtree: true }); }));
const frames = [], marks = [], now = () => Date.now() / 1000; let n = 0;
const cdp = await c.newCDPSession(p); cdp.on("Page.screencastFrame", (e) => { const f = `${String(n++).padStart(6, "0")}.jpg`; writeFileSync(path.join(out, "frames", f), Buffer.from(e.data, "base64")); frames.push([e.metadata.timestamp, f]); cdp.send("Page.screencastFrameAck", { sessionId: e.sessionId }).catch(() => {}); });
const mark = (kind, data) => { marks.push({ at: now(), kind, ...data }); console.log(kind, JSON.stringify(data ?? {})); };
const scene = (caption) => mark("caption", { caption }), skip = () => mark("cut"), show = () => mark("show"), rest = (ms) => p.waitForTimeout(ms);
const wait = async (seconds, work) => { mark("wait", { seconds }); const r = await work(); mark("show"); return r; };
let at = [768, 432]; const move = async (el) => { await el.scrollIntoViewIfNeeded(); const r = await el.boundingBox(), to = [r.x + Math.min(r.width / 2, 200), r.y + r.height / 2]; for (let i = 1; i <= 18; i++) { const k = 1 - (1 - i / 18) ** 3; await p.mouse.move(at[0] + (to[0] - at[0]) * k, at[1] + (to[1] - at[1]) * k); await rest(16); } at = to; };
const click = async (el) => { await el.waitFor(); await move(el); await rest(150); await p.mouse.down(); await rest(70); await p.mouse.up(); };
const btn = (x, s = p) => s.getByRole("button", { name: x, exact: typeof x === "string" }), link = (x, s = p) => s.getByRole("link", { name: x, exact: typeof x === "string" }), main = p.locator("main"), menu = p.getByRole("navigation", { name: "Main" }), title = (x) => p.locator(".work-title", { hasText: x });
const scroll = async (y) => { for (let i = 0; i < 24; i++) { await p.mouse.wheel(0, y / 24); await rest(25); } };
const get = async (u) => (await fetch(api + u)).json(), ready = () => p.waitForFunction(() => !document.querySelector('main [role="status"][aria-label="Loading"]'));
const repo = (await get("/api/repositories")).find((r) => r.full_name.toLowerCase() === REPO.toLowerCase()); const session = () => get(`/api/repositories/${repo.id}/hdr/session`);
const phase = async (...names) => { const until = Date.now() + LONG; for (;;) { const s = await session(); if (names.includes(s?.phase)) return s; if (Date.now() > until) throw new Error("still " + s?.phase); await rest(250); } };
await p.goto(web); await p.evaluate((id) => { localStorage.setItem("rg-repository", String(id)); }, repo.id); await p.goto(web); await ready(); await p.mouse.move(...at);
await cdp.send("Page.startScreencast", { format: "jpeg", quality: 92, maxWidth: 1920, maxHeight: 1080 });
try {
  show(); scene("RepoGuardian looks after a GitHub repository, on your own computer."); await rest(3500);
  scene("Scan a repository."); await click(btn("Refresh")); await wait(3, () => p.getByRole("region", { name: "Analysis progress" }).filter({ hasText: "Finished analyzing" }).waitFor({ timeout: 180000 })); await rest(1200);
  scene("The health report: what needs attention, and why."); await click(link("Full report")); await ready(); await rest(2200); await scroll(500); await rest(2500);
  scene("Every statement has evidence. Possible ones say: check this yourself."); await click(main.getByRole("button", { name: /Evidence$/ }).nth(7)); await rest(3800); await p.keyboard.press("Escape"); await rest(400);
  scene("Ask RHD a question. The answer shows its sources."); await click(link("Ask RHD", menu)); await click(btn("What should I fix first?", main)); await p.locator("article").first().waitFor({ timeout: 60000 }); await ready(); await rest(5200);
  scene("HDR can fix a finding. It uses a free AI model on this computer."); await click(link("Fixes", menu)); await ready(); await rest(2000);
  await click(btn("Connect HDR")); await rest(1500); await wait(2.5, () => p.locator(".hdr-stage.is-ignite").waitFor({ timeout: 300000 })); scene("Connected. The Command Deck opens."); await p.locator(".hdr-stage.is-deck").waitFor(); await rest(3000);
  scene("HDR reads the findings and makes a plan."); await wait(5, () => title(/Choose what|Nothing to choose/).waitFor({ timeout: LONG })); await rest(2000);
  skip(); for (const li of await p.locator(".finds:not(.is-rest) li").all()) { const box = li.locator("input"), mine = (await li.locator(".find-meta").innerText()).split(/\s/)[0] === want; if ((await box.isChecked()) !== mine && (await box.isEnabled())) { await box.focus(); await p.keyboard.press("Space"); } } const yes = p.locator(".consent input"); if (!(await p.locator(".finds input:checked").count())) throw new Error("the finding cannot be chosen"); if (await yes.count() && !(await yes.isChecked())) { await yes.focus(); await p.keyboard.press("Space"); } show();
  scene("You choose what it may fix. This bug was planted in a test copy."); await rest(3200); await click(p.locator(".key.is-approve"));
  scene("First a test that fails, then the smallest fix."); const done = await wait(11, () => phase("commit", "gaveup")); if (done.phase !== "commit") throw new Error("not fixed this time"); await title("Tests pass").waitFor();
  scene("All tests pass. HDR asks before each commit."); await rest(4200); await click(p.locator(".key.is-approve")); await title("1 fix is ready").waitFor();
  scene("The fix report. One local commit, nothing was pushed."); await rest(4500); skip(); console.log("branch", (await session()).findings.find((f) => f.id === want)?.branch); show();
  scene("Back to the normal view. You decide what happens next."); await click(btn("Disconnect")); await p.locator(".hdr-stage").waitFor({ state: "detached" }); await rest(3000);
} catch (e) { console.log("FAILED", e.message); await p.screenshot({ path: path.join(out, "failed.png") }); process.exitCode = 1; }
mark("end"); await cdp.send("Page.stopScreencast"); writeFileSync(path.join(out, "film.json"), JSON.stringify({ frames, marks })); console.log(frames.length, "frames"); await b.close();
