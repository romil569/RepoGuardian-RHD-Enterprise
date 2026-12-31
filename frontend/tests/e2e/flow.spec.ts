import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";
import { API, SAMPLE } from "./setup";

async function writes(): Promise<{ action: string; number: number }[]> {
  return fetch(`${API}/e2e/writes`).then((response) => response.json());
}

const field = (page: Page) => page.getByRole("textbox", { name: "Your question" });

test("ten steps: connect, analyze, read findings and evidence, follow up, decide, audit", async ({ page }) => {
  // 1-2. Open the app and connect a repository from the switcher.
  await page.goto("/");
  await page.getByRole("button", { name: /^Repository:/ }).click();
  await page.getByRole("button", { name: "Connect a repository" }).click();
  const dialog = page.getByRole("dialog", { name: "Connect a repository" });
  await dialog.getByLabel("GitHub repository").fill("not a repository");
  await dialog.getByRole("button", { name: "Connect and analyze" }).click();
  await expect(dialog.getByRole("alert")).toContainText("owner/repository");
  await dialog.getByLabel("GitHub repository").fill(`https://github.com/${SAMPLE}`);
  await dialog.getByRole("button", { name: "Connect and analyze" }).click();
  // 3-4. The analysis reports progress and finishes.
  await expect(dialog).toBeHidden();
  await expect(page.getByRole("region", { name: "Analysis progress" })).toContainText(`Finished analyzing ${SAMPLE}`, { timeout: 30_000 });
  // 5-6. Findings lead to the issue, its investigation and its evidence.
  await page.getByRole("region", { name: "Do this first" }).getByRole("link", { name: /Carrier status returns 500/ }).click();
  const panel = page.getByRole("dialog", { name: "Issue #9" });
  await panel.getByRole("button", { name: /^Investigate/ }).click();
  await expect(panel).toContainText("Status endpoint times out since 1.4.0");
  await expect(panel.getByRole("link", { name: /v1\.4\.0/ }).first()).toHaveAttribute("href", /releases\/tag\/v1\.4\.0/);
  // 7. A question, its sources and a follow-up.
  await page.goto("/chat");
  await field(page).fill("Investigate issue #9");
  await field(page).press("Enter");
  await page.getByRole("button", { name: "Show source 1" }).first().click();
  await expect(page.getByRole("complementary", { name: "Sources" }).locator('[aria-current="true"]')).toContainText("#9");
  await field(page).fill("Who opened it?");
  await field(page).press("Enter");
  await expect(page.locator("article")).toHaveCount(2);
  await expect(page.locator("article").last()).toContainText("sample-reporter");
  // 8-9. Approve one suggestion and reject another. Only the approved one is written.
  const before = (await writes()).length;
  await page.getByRole("complementary").first().getByRole("link", { name: /Approvals/ }).click();
  const first = page.locator("main li.card").first();
  await first.getByRole("button", { name: /^Approve/ }).click();
  await page.getByRole("button", { name: /^Decided [1-9]/ }).click({ timeout: 10_000 });
  await expect(page.locator("main li.card").first()).toContainText("Executed");
  expect((await writes()).length).toBeGreaterThan(before);
  await page.goto("/issues?view=incomplete");
  await page.getByRole("button", { name: /it doesn't work/ }).click();
  await page.getByRole("button", { name: /^Investigate/ }).click();
  await page.getByRole("link", { name: "Review", exact: true }).click();
  const count = (await writes()).length;
  const item = page.locator("main li.card").filter({ hasText: "#11" }).first();
  await item.getByRole("button", { name: "Reject" }).click();
  await item.getByRole("textbox", { name: /Reason/ }).fill("The reporter already answered elsewhere");
  await item.getByRole("button", { name: "Reject" }).click();
  await expect(page.locator("main li.card").filter({ hasText: "#11" })).toHaveCount(0);
  expect((await writes()).length).toBe(count);
  // 10. The audit log lists both decisions and is intact.
  await page.goto("/audit-log");
  await expect(page.getByText("The log is consistent.")).toBeVisible();
  await page.getByLabel("Event type").selectOption("RECOMMENDATION_REJECTED");
  await expect(page.locator("main li").first()).toContainText("Rejected");
  await page.getByLabel("Event type").selectOption("GITHUB_ACTION_EXECUTED");
  await expect(page.locator("main li").first()).toContainText("Executed");
});

test("conversations: new, search, rename, delete", async ({ page }) => {
  for (const question of ["Where is our technical debt?", "What changed this week?"]) {
    await page.goto(`/chat?q=${encodeURIComponent(question)}`);
    await expect(page).toHaveURL(/c=/);
  }
  const side = page.getByRole("region", { name: "Conversations" });
  await expect(side.getByRole("link", { name: "What changed this week?" }).first()).toBeVisible();
  await page.getByRole("link", { name: "New conversation" }).click();
  await expect(page.locator("article")).toHaveCount(0);
  await expect(field(page)).toBeFocused();
  await side.getByRole("link", { name: "Where is our technical debt?" }).first().click();
  await expect(page.locator("article")).toHaveCount(1);
  await side.getByRole("button", { name: "Options for Where is our technical debt?" }).first().click();
  await page.getByLabel("Name").fill("Debt review");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(side.getByRole("link", { name: "Debt review" })).toBeVisible();
  await side.getByRole("button", { name: "Options for Debt review" }).click();
  await page.getByRole("button", { name: "Delete" }).click();
  await page.getByRole("dialog", { name: "Delete this conversation?" }).getByRole("button", { name: "Delete" }).click();
  await expect(side.getByRole("link", { name: "Debt review" })).toHaveCount(0);
});

test("command palette works from the keyboard", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("h1:visible")).toBeVisible();
  await page.keyboard.press("Control+k");
  const search = page.getByRole("combobox", { name: "Search pages, issues" });
  await expect(search).toBeFocused();
  await search.fill("transparency");
  await expect(page.getByRole("option", { name: /#14/ })).toBeVisible();
  await search.press("ArrowDown");
  await search.press("Enter");
  await expect(page.getByRole("dialog", { name: "Issue #14" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page).toHaveURL(/\/issues$/);
  for (let round = 0; round < 5; round += 1) { // pressed right after Escape, the shortcut used to be lost
    await page.keyboard.press("Control+k");
    await expect(search).toBeFocused();
    await page.keyboard.press("Escape");
    await page.keyboard.press("Control+k");
    await expect(search).toBeFocused();
    await page.waitForTimeout(100);
    await expect(search).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(search).toHaveCount(0);
  }
});

test("issue filters, search and sorting change the list", async ({ page }) => {
  await page.goto("/issues");
  await page.getByRole("button", { name: /^Security/ }).click();
  await expect(page.getByRole("button", { name: /SQL injection/ })).toBeVisible();
  await expect(page.getByRole("button", { name: /dark mode/ })).toHaveCount(0);
  await page.getByRole("button", { name: /^Open \d/ }).click();
  await page.getByRole("searchbox", { name: "Search issues" }).fill("csv");
  await expect(page.locator("main li")).toHaveCount(1);
  await page.getByRole("searchbox", { name: "Search issues" }).fill("");
  await page.getByLabel("Sort by").selectOption("newest");
  await expect(page.locator("main li").first()).toContainText("#24");
});

test("downloads contain the report, the answer and the diagram", async ({ page }) => {
  await page.goto("/");
  let wait = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download report" }).click();
  expect((await wait).suggestedFilename()).toMatch(/^repoguardian-.*\.md$/);
  await page.goto("/architecture");
  await page.getByRole("button", { name: /^API/ }).press("Enter");
  await expect(page.getByText(/^API: uses/)).toBeVisible();
  wait = page.waitForEvent("download");
  await page.getByRole("button", { name: "SVG" }).click();
  expect((await wait).suggestedFilename()).toBe("layers.svg");
});

test("theme choice is kept after a reload", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Theme" }).click();
  await page.getByRole("button", { name: "Dark" }).click();
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
});

test("the first visit shows onboarding and no invented data", async ({ page }) => {
  await page.route(`${API}/api/repositories`, (route) => route.fulfill({ json: [], headers: { "Access-Control-Allow-Origin": "*" } }));
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Know what your repository needs next");
  await expect(page.getByLabel("GitHub repository")).toBeVisible();
  await expect(page.getByText("Analysis only reads from GitHub.", { exact: false })).toBeVisible();
  await expect(page.getByRole("region", { name: "Health" })).toHaveCount(0);
});

test("a server that is not running is explained, and trying again works", async ({ page }) => {
  await page.route(`${API}/**`, (route) => route.abort());
  await page.goto("/issues");
  await expect(page.getByRole("alert").filter({ hasText: "is not answering" })).toBeVisible();
  await page.unroute(`${API}/**`);
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.locator("h1:visible")).toHaveText("Issues");
});

test("a failed question keeps the text and shows the reason", async ({ page }) => {
  await page.route(`${API}/api/rhd/query`, (route) => route.fulfill({ status: 429, json: { detail: "Too many requests. Wait a minute and try again" }, headers: { "Access-Control-Allow-Origin": "*" } }));
  await page.goto("/chat");
  await field(page).fill("What should I fix first?");
  await field(page).press("Enter");
  await expect(page.getByRole("alert").filter({ hasText: "Too many requests" })).toBeVisible();
  await expect(field(page)).toHaveValue("What should I fix first?");
});

test("a slow answer can be stopped", async ({ page }) => {
  await page.route(`${API}/api/rhd/query`, async (route) => { await new Promise((resolve) => setTimeout(resolve, 5000)); await route.continue().catch(() => undefined); });
  await page.goto("/chat");
  await field(page).fill("What should I fix first?");
  await field(page).press("Enter");
  await page.getByRole("button", { name: "Stop" }).click();
  await expect(field(page)).toHaveValue("What should I fix first?");
  await expect(page.getByRole("button", { name: "Send" })).toBeEnabled();
});

test("old addresses lead to the new pages", async ({ page }) => {
  for (const [from, to] of [["/mission-control", "/"], ["/weekly", "/brief"], ["/models", "/settings"]]) {
    await page.goto(from);
    expect(new URL(page.url()).pathname).toBe(to);
  }
});

test("repository text cannot run as code", async ({ page }) => {
  await page.route(/\/api\/repositories\/\d+\/issues(\?|$)/, async (route) => {
    const response = await route.fetch();
    const issues = await response.json();
    issues[0] = { ...issues[0], title: "<img src=x onerror=window.hacked=1>", html_url: "javascript:window.hacked=1", priority_score: 9 };
    await route.fulfill({ response, json: issues });
  });
  await page.goto("/issues");
  await page.getByRole("button", { name: /onerror/ }).click();
  await expect(page.getByRole("dialog").getByText("View on GitHub")).toBeVisible();
  await expect(page.getByRole("dialog").getByRole("link", { name: /View on GitHub/ })).toHaveCount(0);
  expect(await page.evaluate(() => (window as unknown as { hacked?: number }).hacked)).toBeUndefined();
});

test("settings run the quality check and show the write rule", async ({ page }) => {
  await page.goto("/settings");
  await expect(page.getByText("On, with approval")).toBeVisible();
  await page.getByRole("region", { name: "Quality check" }).getByRole("button", { name: "Run now" }).click();
  await expect(page.getByRole("cell", { name: "Facts without a valid source" })).toBeVisible();
});

test("an answer shows a drawing only when there is one, and the drawing can be saved", async ({ page }) => {
  await page.goto("/chat?q=Is%20it%20ready%20for%20a%20release%3F");
  await expect(page.locator("article")).toContainText("Release status");
  await expect(page.locator("article")).not.toContainText("nothing to draw");
  await page.goto("/chat?q=Show%20me%20the%20architecture");
  const saved = page.waitForEvent("download");
  await page.locator("article").getByRole("button", { name: "SVG" }).first().click();
  const path = await (await saved).path();
  expect(readFileSync(path, "utf8")).toContain("<svg");
});
