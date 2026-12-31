import { mkdirSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, test, type BrowserContext, type Locator, type Page } from "@playwright/test";
import { API } from "./setup";

/** Clicks every control on every page and reports the ones that do nothing or cause an error. */
const PAGES = ["/", "/chat", "/chat?q=Investigate%20issue%20%239", "/issues", "/issues?issue=9", "/pull-requests", "/releases", "/architecture", "/brief", "/history", "/history?report=current", "/fixes", "/review-queue", "/audit-log", "/repositories", "/settings"];
const CONTROLS = "button, a[href], select, summary, input, textarea, [role=button], [role=tab], [role=option], [tabindex='0']:not([role=region])"; // a region is an area that the keyboard can scroll, not a control
const IRREVERSIBLE = /^(Remove|Delete|Remove repository|Delete conversation|Copied)$/;

type Control = { index: number; name: string; tag: string; idle: boolean; group: string; asked: boolean };

async function settle(page: Page) {
  await page.waitForLoadState("domcontentloaded");
  await expect(page.locator("main").getByRole("status", { name: "Loading" })).toHaveCount(0);
  await page.waitForTimeout(120);
}

/** The first line of an error, and what the click was waiting for. */
const why = (error: unknown) => { const lines = String(error).split("\n"); return `${lines[0].slice(0, 160)} ${lines.filter((line) => /intercepts|not stable|not visible|outside|detached|not enabled/.test(line)).slice(-1)[0]?.trim().slice(0, 240) ?? ""}`.trim(); };

/** Finds the same control again after a reload. Lists such as the conversations may have grown meanwhile. */
async function again(scope: Locator, control: Control) {
  const label = (name: string) => name.replace(/Why:.*/, "").replace(/\d+/g, "").replace("Investigate again", "Investigate"); // counts and the first investigation change while the tests work
  const find = async () => (await controls(scope)).find((item) => label(item.name) === label(control.name) && item.tag === control.tag);
  let match = await find();
  for (let attempt = 0; attempt < 10; attempt += 1) { // an answer that is still arriving moves the controls below it
    await scope.page().waitForTimeout(80);
    const next = await find();
    if (next?.index === match?.index) break;
    match = next;
  }
  return match ? scope.locator(CONTROLS).nth(match.index) : null;
}

/** Lists what a person can click. Rows of one list count once per kind, up to two rows. */
function controls(scope: Locator): Promise<Control[]> {
  return scope.locator(CONTROLS).evaluateAll((nodes) => {
    const seen = new Map<string, number>();
    return nodes.flatMap((node, index) => {
      const item = node as HTMLElement;
      const box = item.getBoundingClientRect();
      if (!box.width || !box.height || !item.checkVisibility({ contentVisibilityAuto: true, visibilityProperty: true }) || getComputedStyle(item).visibility === "hidden" || (item as HTMLButtonElement).disabled || item.closest("[aria-hidden=true], [inert], nextjs-portal")) return [];
      const name = (item.getAttribute("aria-label") || (item as HTMLInputElement).labels?.[0]?.textContent || item.textContent || item.getAttribute("title") || item.tagName).trim().replace(/\s+/g, " ").slice(0, 70);
      if (name.includes("Next.js Dev Tools")) return [];
      const row = item.closest("li, tr, article");
      const group = row ? `${row.parentElement?.className}|${item.className}|${item.getAttribute("aria-label")?.replace(/[#\d].*/, "") ?? ""}|${row.contains(item) ? item.tagName : ""}` : `${item.tagName}|${name}`;
      const count = (seen.get(group) ?? 0) + 1;
      seen.set(group, count);
      if (row && !item.closest("nav, header") && count > 2) return [];
      const here = item.getAttribute("href");
      const idle = item.getAttribute("aria-current") !== null || item.getAttribute("aria-pressed") === "true" || item.getAttribute("aria-selected") === "true" || (here !== null && new URL(here, location.href).href === location.href) || (item as HTMLInputElement).checked === true;
      return [{ index, name, tag: item.tagName.toLowerCase(), idle, group, asked: !!item.closest("li") && /[?&]c=/.test(item.closest("li")?.querySelector("a")?.getAttribute("href") ?? "") }];
    });
  });
}

const state = (page: Page) =>
  page.evaluate(() => [location.href, document.documentElement.className, document.documentElement.dataset.theme, document.body.innerHTML, [...document.querySelectorAll("input, select, textarea")].map((item) => (item as HTMLInputElement).value).join("|"), scrollY, [...document.querySelectorAll("main, [role=dialog], main *")].reduce((sum, item) => sum + item.scrollTop + item.scrollLeft, 0)].join("\n")).catch(() => "navigating");

async function operate(page: Page, target: Locator, control: Control) {
  if ((await target.getAttribute("aria-pressed")) === "true") return ["already chosen"]; // the layouts share one server, so another one may have made this choice meanwhile
  if (control.name !== "Skip to content") await target.scrollIntoViewIfNeeded({ timeout: 4000 });
  const before = await state(page);
  const effects: string[] = [];
  const onPopup = (popup: Page) => effects.push(`tab ${popup.url()}`);
  const onDownload = () => effects.push("download");
  const onRequest = (request: { url(): string; resourceType(): string }) => request.resourceType() === "fetch" && effects.push("request");
  const onChooser = () => effects.push("file chooser");
  page.on("filechooser", onChooser);
  page.on("popup", onPopup).on("download", onDownload).on("request", onRequest);
  if (control.tag === "select") {
    const values = await target.locator("option").evaluateAll((items) => items.map((item) => (item as HTMLOptionElement).value));
    const current = await target.inputValue();
    const other = values.find((value) => value !== current);
    if (other === undefined) effects.push("only one option");
    else await target.selectOption(other);
  } else if (control.tag === "textarea" || (control.tag === "input" && !["checkbox", "radio"].includes((await target.getAttribute("type")) ?? ""))) await target.fill(`label ${Date.now()}`);
  else if (control.name === "Skip to content") await target.press("Enter"); // appears only when reached with the keyboard
  else await target.click({ timeout: 4000 });
  for (let attempt = 0; attempt < 15 && !effects.length && (await state(page)) === before; attempt += 1) await page.waitForTimeout(60);
  if ((await state(page)) !== before) effects.push("page changed");
  page.off("filechooser", onChooser);
  page.off("popup", onPopup).off("download", onDownload).off("request", onRequest);
  return effects;
}

async function sandbox(context: BrowserContext) {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await context.route((url) => !["127.0.0.1", "localhost"].includes(url.hostname), (route) => route.fulfill({ contentType: "text/html", body: "outside" }));
}

/** The app holds one HDR session at a time and the layouts share one server, so only one of them may press the buttons of Fixes at once. */
const turn = join(tmpdir(), `repoguardian-fixes-${process.ppid}`);
let mine = false;
async function takeTurn(page: Page) {
  while (!mine) {
    try { mkdirSync(turn); mine = true; } catch { await page.waitForTimeout(500); }
  }
}
/** What an earlier press or an earlier test connected would hide the choices on Fixes. */
async function endSessions() {
  for (const { id } of await (await fetch(`${API}/api/repositories`)).json()) await fetch(`${API}/api/repositories/${id}/hdr/session`, { method: "DELETE" });
}
test.afterEach(async () => {
  if (mine) { await endSessions(); rmSync(turn, { recursive: true, force: true }); }
  mine = false;
});

for (const path of PAGES) {
  test(`every control works on ${path}`, async ({ page, context }, info) => {
    test.setTimeout(1_800_000); // Overview has about 170 presses, each on a fresh page
    await sandbox(context);
    const theme = info.project.name.endsWith("dark") ? "dark" : "light";
    await page.emulateMedia({ colorScheme: theme });
    const problems: string[] = [];
    let now = "";
    page.on("console", (message) => message.type() === "error" && !/Failed to load resource/.test(message.text()) && problems.push(`${now}: console ${message.text().slice(0, 160)}`));
    page.on("pageerror", (error) => problems.push(`${now}: ${error.message.slice(0, 160)}`));
    // 409 on a decision: another layout, which shares the server, decided the same item a moment earlier. The server must refuse the second one.
    const decided = (response: { status(): number; url(): string }) => response.status() === 409 && /\/action-recommendations\/\d+\/(approve|reject)$/.test(response.url());
    page.on("response", (response) => response.status() >= 400 && !decided(response) && problems.push(`${now}: ${response.status()} ${response.url()}`));
    if (path === "/fixes") await takeTurn(page);
    const open = async () => {
      if (path === "/fixes") await endSessions();
      await page.goto(path);
      await settle(page);
      if (path.includes("?q=")) await expect(page.locator("article").getByText("How this was answered")).toBeVisible();
    };
    await open();
    // The frame around the pages is the same everywhere, so it is clicked on the first page only.
    const covered = (await page.getByRole("dialog").count()) > 0;
    const scope = covered ? page.getByRole("dialog").last() : path === "/" ? page.locator("body") : page.locator("main");
    let clicked = 0;
    let asked = 0; // every question adds a conversation to the menu. Four of these controls are enough, or each press would add more work for the next one
    const often = new Map<string, number>(); // something new on the page itself, such as "Open fixes" after a report was sent, stays there for every later control. Two presses are enough
    const gone: string[] = []; // the four layouts share one server, so another one may have dealt with an item meanwhile
    const list = (await controls(scope)).filter((item) => !item.idle);
    for (const control of list) {
      now = `${path} "${control.name}"`;
      await open();
      const target = await again(scope, control);
      if (!target && path === "/review-queue" && clicked) continue; // a decision made by an earlier click removed it
      if (!target) { gone.push(`${now}: gone after a reload`); continue; }
      const dialogs = await page.getByRole("dialog").count();
      try {
        const effects = await operate(page, target, control);
        clicked += 1;
        if (!effects.length) problems.push(`${now}: nothing happened`);
      } catch (error) {
        problems.push(`${now}: ${why(error)}`);
        continue;
      }
      // One level deeper: what this control opened, in a dialog or in the page itself.
      const left = () => new URL(page.url()).pathname !== new URL(path, page.url()).pathname;
      if (left()) continue;
      await page.waitForLoadState("networkidle").catch(() => undefined);
      await page.waitForTimeout(400);
      if (left()) continue; // a slow computer opens the next page only now
      const opened = (await page.getByRole("dialog").count()) > dialogs;
      const inner = () => (opened ? page.getByRole("dialog").last() : scope);
      const known = new Set(list.map((item) => item.name));
      const inside = (await controls(inner()).catch(() => [])).filter((item) => !item.idle && !IRREVERSIBLE.test(item.name) && (opened || !known.has(item.name)) && (!item.asked || (asked += 1) <= 4) && (opened || often.set(item.name, (often.get(item.name) ?? 0) + 1).get(item.name)! <= 2)).slice(0, 30);
      for (const item of inside) {
        now = `${path} "${control.name}" > "${item.name}"`;
        for (const last of [false, true]) { // a second try, because another layout may refresh or finish something at the same moment
          await open();
          const opener = await again(scope, control);
          if (opener) await operate(page, opener, control).catch(() => []);
          await page.waitForLoadState("networkidle").catch(() => undefined);
          await page.waitForTimeout(400);
          try {
            const found = await again(inner(), item);
            if (!found) break; // filtered lists differ after the item was handled once
            const effects = await operate(page, found, item);
            clicked += 1;
            if (!effects.length) problems.push(`${now}: nothing happened`);
            break;
          } catch (error) {
            if (last) problems.push(`${now}: ${why(error)}`);
          }
        }
      }
    }
    console.log(`CLICKED ${info.project.name} ${path} ${clicked}`);
    if (gone.length > 3) problems.push(...gone);
    expect([...new Set(problems)]).toEqual([]);
  });
}
