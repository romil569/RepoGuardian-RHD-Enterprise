import { execFileSync } from "node:child_process";
import { expect, test, type Page } from "@playwright/test";
import { API } from "./setup";

/** The Command Deck with a real small clone, real tests and real commits. Only the model's answers are fixed. */
test.describe.configure({ mode: "serial" });

const post = (path: string, body: object = {}) => fetch(`${API}${path}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
const stage = (page: Page) => page.locator(".hdr-stage");
const title = (page: Page, text: string | RegExp) => page.locator(".work-title", { hasText: text });
const approve = (page: Page) => page.locator(".key.is-approve");
const dock = (page: Page, name: string) => page.getByRole("group", { name: "HDR controls" }).getByRole("button", { name });
const git = (clone: string, ...args: string[]) => execFileSync("git", args, { cwd: clone, encoding: "utf8" }).trim();

async function open(page: Page) {
  await page.goto("/fixes");
  await expect(page.getByRole("button", { name: "Connect HDR" })).toBeVisible();
  const clone = await page.getByLabel("Copies found on this computer").inputValue();
  return clone;
}
async function connect(page: Page) {
  const clone = await open(page);
  await page.getByRole("button", { name: "Connect HDR" }).click();
  await expect(title(page, "Choose what")).toBeVisible({ timeout: 25_000 });
  return clone;
}
/** Only ISSUE-18 stays chosen. */
async function onlyFirst(page: Page) {
  await expect(page.locator(".finds input:checked")).toHaveCount(2); // a change that only touches a document waits for the person to choose it
  await page.locator(".finds li", { hasText: "ISSUE-24" }).getByRole("checkbox").focus();
  await page.keyboard.press("Space");
  await expect(page.locator(".finds input:checked")).toHaveCount(1);
  await page.locator(".consent input").focus();
  await page.keyboard.press("Space");
}

test.beforeEach(async () => { await post("/e2e/hdr", { reset: true }); });
test.afterAll(async () => { await post("/e2e/hdr", { reset: true }); });

test("nothing neon and no session until Connect HDR is pressed", async ({ page }) => {
  await open(page);
  await expect(stage(page)).toHaveCount(0);
  const repository = (await (await fetch(`${API}/api/repositories`)).json())[0].id;
  expect(await (await fetch(`${API}/api/repositories/${repository}/hdr/session`)).json()).toBeNull();
});

test("without Ollama the deck never opens, and the normal page says why", async ({ page }) => {
  await post("/e2e/hdr", { ollama: false });
  await page.goto("/fixes");
  await page.getByRole("button", { name: "Connect HDR" }).click();
  await expect(page.locator(".plate")).toContainText("HDR did not connect");
  await expect(page.locator(".deck")).toHaveCount(0);
  await expect(stage(page)).toHaveCount(0, { timeout: 10_000 });
  await expect(page.getByRole("alert").filter({ hasText: "Ollama is not running" })).toBeVisible();
});

test("approve one fix, read its proof, commit, undo and put it back", async ({ page }) => {
  const clone = await connect(page);
  await expect(approve(page)).toBeDisabled(); // running the project's code needs its own yes
  await onlyFirst(page);
  await approve(page).click();
  await expect(title(page, "Tests pass")).toBeVisible({ timeout: 30_000 });
  await expect(page.locator(".b-work")).toContainText("return x, y");
  expect(git(clone, "log", "--all", "--format=%s")).not.toContain("Draw map markers"); // no commit before the yes
  await approve(page).click();
  await expect(title(page, "1 fix is ready")).toBeVisible();
  expect(git(clone, "log", "-1", "--format=%s", "hdr/issue-18")).toBe("Draw map markers in the right place");
  expect(git(clone, "rev-parse", "--abbrev-ref", "HEAD")).toBe("main");
  await dock(page, "Undo").click();
  await expect(title(page, "Undone")).toBeVisible();
  expect(git(clone, "branch", "--list", "hdr/issue-18")).toBe("");
  await page.getByRole("button", { name: "Put this fix back" }).click();
  await expect(title(page, "1 fix is ready")).toBeVisible();
  expect(git(clone, "branch", "--list", "hdr/issue-18")).toContain("hdr/issue-18");

  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download the fix report" }).or(page.getByRole("link", { name: "Download the fix report" })).click();
  expect((await download).suggestedFilename()).toMatch(/\.md$/);
  await page.getByRole("button", { name: "Normal view" }).click();
  await expect(stage(page)).toHaveCount(0);
  await page.getByRole("button", { name: "Open the Command Deck" }).click();
  await page.getByRole("button", { name: "Disconnect" }).click();
  await expect(page.getByRole("status").filter({ hasText: "1 local commit is kept" })).toBeVisible();
});

test("rejecting the commit leaves the clone as it was", async ({ page }) => {
  const clone = await connect(page);
  const before = [git(clone, "rev-parse", "HEAD"), git(clone, "status", "--porcelain"), git(clone, "branch", "--list")];
  await onlyFirst(page);
  await approve(page).click();
  await expect(title(page, "Tests pass")).toBeVisible({ timeout: 30_000 });
  await dock(page, "Reject").click();
  await expect(title(page, "Tests pass")).toHaveCount(0);
  await expect(page.locator(".status")).not.toContainText("Waiting for your approval");
  expect([git(clone, "rev-parse", "HEAD"), git(clone, "status", "--porcelain"), git(clone, "branch", "--list")]).toEqual(before);
});

test("leaving at the plan changes no file, and Stop ends the work", async ({ page }) => {
  let clone = await connect(page);
  await page.getByRole("button", { name: "Disconnect" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Nothing was committed" })).toBeVisible();
  expect(git(clone, "status", "--porcelain") + git(clone, "branch", "--list", "hdr/*")).toBe("");

  clone = await connect(page);
  await onlyFirst(page);
  await post("/e2e/hdr", { wait: 3 });
  await approve(page).click();
  await dock(page, "Stop").click();
  await expect(title(page, "Stopped")).toBeVisible({ timeout: 20_000 });
  expect(git(clone, "status", "--porcelain")).toBe("");
  expect(git(clone, "rev-parse", "--abbrev-ref", "HEAD")).toBe("main");
});

test("Fast stops after two failed tries, and Careful starts only when it is asked for", async ({ page }) => {
  await post("/e2e/hdr", { mode: "fails" });
  const clone = await connect(page);
  await onlyFirst(page);
  await approve(page).click();
  await expect(title(page, "Not fixed")).toBeVisible({ timeout: 40_000 });
  await expect(page.locator(".tries li")).toHaveCount(2);
  expect(git(clone, "status", "--porcelain")).toBe("");
  await page.waitForTimeout(1500);
  await expect(title(page, "Not fixed")).toBeVisible(); // it does not go on by itself
  await post("/e2e/hdr", { mode: "works" });
  await page.getByRole("button", { name: "Try again with Careful" }).click();
  await expect(title(page, "Tests pass")).toBeVisible({ timeout: 40_000 });
  await expect(page.locator(".b-work")).toContainText("do not prove that a change is right");
  await expect(approve(page)).toContainText("Approve commit");
});

test("Careful, chosen before connecting, stops after three failed tries and commits nothing", async ({ page }) => {
  await post("/e2e/hdr", { mode: "fails" });
  await page.goto("/fixes");
  await page.getByRole("button", { name: "Careful", exact: true }).click();
  const clone = await page.getByLabel("Copies found on this computer").inputValue();
  await page.getByRole("button", { name: "Connect HDR" }).click();
  await expect(title(page, "Choose what")).toBeVisible({ timeout: 25_000 });
  await onlyFirst(page);
  await approve(page).click();
  await expect(title(page, "Not fixed")).toBeVisible({ timeout: 40_000 });
  await expect(page.locator(".tries li")).toHaveCount(3);
  await expect(page.getByRole("button", { name: "Try again with Careful" })).toHaveCount(0);
  expect(git(clone, "status", "--porcelain")).toBe("");
});

test("plan only writes plans and never offers a fix", async ({ page }) => {
  const clone = await open(page);
  await page.getByRole("button", { name: "Plan only" }).click();
  await page.getByRole("button", { name: "Connect HDR" }).click();
  await expect(title(page, "Choose what")).toBeVisible({ timeout: 25_000 });
  await expect(page.locator(".consent")).toHaveCount(0);
  await approve(page).click();
  await expect(title(page, "ready")).toBeVisible();
  expect(git(clone, "status", "--porcelain") + git(clone, "branch", "--list", "hdr/*")).toBe("");
});

test("a lost connection returns to the normal page with the reason", async ({ page }) => {
  await connect(page);
  await post("/e2e/hdr", { ollama: false });
  await expect(stage(page)).toHaveCount(0, { timeout: 30_000 });
  await expect(page.getByRole("alert").filter({ hasText: "Ollama" })).toBeVisible();
});

test("harmful HTML from an issue stays plain text", async ({ page }) => {
  await page.route("**/hdr/session", async (route) => {
    const response = await route.fetch(), body = await response.json();
    for (const item of body?.findings ?? []) { item.title = "<img src=x onerror=\"window.hacked=1\">"; item.cause = item.reason = "<script>window.hacked=1</script>"; }
    await route.fulfill({ response, json: body });
  });
  await connect(page);
  await expect(page.locator(".find-title").first()).toHaveText("<img src=x onerror=\"window.hacked=1\">");
  await expect(page.locator(".deck img")).toHaveCount(0);
  expect(await page.evaluate(() => (window as { hacked?: number }).hacked)).toBeUndefined();
});

test("keyboard only, with reduced motion", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await open(page);
  await page.getByRole("button", { name: "Connect HDR" }).focus();
  await page.keyboard.press("Enter");
  await expect(title(page, "Choose what")).toBeVisible({ timeout: 25_000 });
  expect(await page.evaluate(() => document.getAnimations().filter((item) => item.playState === "running" && (item.effect?.getComputedTiming().iterations ?? 1) === Infinity).length)).toBe(0);
  await expect(page.locator("#main")).toBeVisible();
  for (let press = 0; press < 40; press += 1) { // the page behind the deck cannot be reached; nextjs-portal is the button of the development server
    await page.keyboard.press("Tab");
    expect(await page.evaluate(() => document.activeElement === document.body || !!document.activeElement?.closest(".hdr-stage, nextjs-portal"))).toBe(true);
  }
  await page.locator(".consent input").focus();
  await page.keyboard.press("Space");
  await expect(approve(page)).toBeEnabled();
});
