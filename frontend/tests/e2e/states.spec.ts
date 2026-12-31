import { expect, test, type Page } from "@playwright/test";
import { API } from "./setup";

/** Every page while it loads, when the server fails, and when a repository has nothing in it. */
const DATA_PAGES = ["/", "/issues", "/pull-requests", "/releases", "/architecture", "/brief", "/history", "/fixes", "/review-queue", "/audit-log", "/settings"];
const cors = { "Access-Control-Allow-Origin": "*" };
const isData = (url: URL) => url.origin === API && !["/api/repositories", "/api/v5/notifications", "/api/v5/conversations"].includes(url.pathname) && url.pathname.startsWith("/api/");

function watch(page: Page) {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(`${page.url()} ${error.message}`));
  return errors;
}

for (const theme of ["light", "dark"] as const) {
  test(`a failing server is explained on every page (${theme})`, async ({ page }) => {
    await page.emulateMedia({ colorScheme: theme });
    const errors = watch(page);
    await page.route(isData, (route) => route.fulfill({ status: 500, json: { detail: "Internal Server Error" }, headers: cors }));
    for (const path of DATA_PAGES) {
      await page.goto(path);
      await expect(page.locator("h1:visible"), path).toBeVisible();
      await expect(page.locator("main").getByRole("alert").first(), path).toBeVisible();
      await expect(page.locator("main").getByRole("status", { name: "Loading" }), path).toHaveCount(0);
      expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), path).toBe(0);
    }
    // Trying again works without a reload.
    await page.goto("/issues");
    await expect(page.locator("main").getByRole("alert")).toBeVisible();
    await page.unroute(isData);
    await page.locator("main").getByRole("button", { name: "Try again" }).first().click();
    await expect(page.locator("main").getByRole("button", { name: /Carrier status returns 500/ })).toBeVisible();
    expect(errors).toEqual([]);
  });

  test(`loading is shown on every page (${theme})`, async ({ page }) => {
    await page.emulateMedia({ colorScheme: theme });
    const errors = watch(page);
    await page.route(isData, () => undefined); // never answers
    for (const path of DATA_PAGES) {
      await page.goto(path);
      await expect(page.locator("main").getByRole("status", { name: "Loading" }).first(), path).toBeVisible();
      await expect(page.locator("main").getByRole("alert"), path).toHaveCount(0);
    }
    expect(errors).toEqual([]);
  });

  test(`a repository without issues, pull requests or releases is explained (${theme})`, async ({ page }) => {
    await page.emulateMedia({ colorScheme: theme });
    const errors = watch(page);
    const empty: Record<string, unknown> = { issues: [], "pull-requests": [], releases: [] };
    await page.route((url) => url.origin === API && /\/api\/repositories\/\d+\/(issues|pull-requests|releases)$/.test(url.pathname), (route) => route.fulfill({ json: empty[new URL(route.request().url()).pathname.split("/").pop() as string], headers: cors }));
    await page.route((url) => url.origin === API && url.pathname === "/api/review-queue", (route) => route.fulfill({ json: [], headers: cors }));
    await page.route((url) => url.origin === API && url.pathname === "/api/audit-log", (route) => route.fulfill({ json: { total: 0, items: [] }, headers: cors }));
    await page.route((url) => url.origin === API && url.pathname.endsWith("/architecture"), (route) => route.fulfill({ json: { status: "READY", artifacts: [], cycles: [], most_imported: [], largest_files: [] }, headers: cors }));
    for (const path of ["/issues", "/pull-requests", "/releases", "/architecture", "/review-queue", "/audit-log"]) {
      await page.goto(path);
      await expect(page.locator("main"), path).toContainText(/(No |Nothing|nothing|not |none)/);
      await expect(page.locator("main").getByRole("alert"), path).toHaveCount(0);
      await expect(page.locator("main").getByRole("status", { name: "Loading" }), path).toHaveCount(0);
    }
    expect(errors).toEqual([]);
  });

  test(`every page leads to connecting a repository when there is none (${theme})`, async ({ page }) => {
    await page.emulateMedia({ colorScheme: theme });
    const errors = watch(page);
    await page.route(`${API}/api/repositories`, (route) => route.fulfill({ json: [], headers: cors }));
    for (const path of ["/", "/chat", "/issues", "/pull-requests", "/releases", "/architecture", "/brief", "/repositories"]) {
      await page.goto(path);
      await expect(page.locator("main"), path).toContainText(/connect|analy[sz]e/i);
      await expect(page.locator("main").getByRole("alert"), path).toHaveCount(0);
    }
    expect(errors).toEqual([]);
  });
}

test("the first analysis shows its issues before the rest is finished", async ({ page }) => {
  const errors = watch(page);
  const stages = [["SYNC_ISSUES", "Reading issues", "DONE"], ["SYNC_PULL_REQUESTS", "Reading pull requests", "RUNNING"]].map(([name, label, status]) => ({ name, label, status, result: null }));
  await page.route(`${API}/api/repositories`, async (route) => { const response = await route.fetch(), rows = await response.json(); await route.fulfill({ response, json: [{ ...rows[0], last_synced_at: null }] }); });
  await page.route(`${API}/api/v5/notifications`, (route) => route.fulfill({ json: { items: [{ id: "x", kind: "running", title: "Analyzing", detail: "", href: "/?job=early", repository: "a/b", created_at: null }] }, headers: cors }));
  await page.route(`${API}/api/v5/jobs/early`, (route) => route.fulfill({ json: { status: "RUNNING", stages, progress: 20, error: null }, headers: cors }));
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "First results" })).toBeVisible();
  await expect(page.locator("main")).toContainText("Carrier status returns 500");
  await expect(page.locator("main")).toContainText("You can keep using the app");
  expect(errors).toEqual([]);
});
