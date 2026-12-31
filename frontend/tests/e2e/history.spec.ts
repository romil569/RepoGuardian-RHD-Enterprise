import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";

test("a report opens with labels, shows its evidence beside it, and survives export and import", async ({ page }) => {
  await page.goto("/history");
  await page.locator("main li").first().getByRole("link").click();
  await expect(page).toHaveURL(/report=/);
  const address = page.url();
  // Every statement carries a label. A click shows its sources without leaving the page.
  const row = page.getByRole("button", { name: /^Interpretation.*Issue #/ }).first();
  await row.click();
  const panel = page.getByRole("dialog", { name: "Evidence" });
  await expect(panel).toContainText("It can be wrong");
  await expect(panel.getByRole("link").first()).toHaveAttribute("href", /^https:\/\/github\.com\/.+\/(issues|pull)\/\d+$/);
  await page.keyboard.press("Escape");
  await expect(panel).toBeHidden();
  await expect(row).toBeFocused();
  expect(page.url()).toBe(address);
  await page.getByRole("button", { name: "Facts", exact: true }).click();
  await expect(page.getByRole("button", { name: /^Interpretation/ })).toHaveCount(0);
  await expect(page.getByRole("button", { name: /^Fact/ }).first()).toBeVisible();
  // Export, then import the same file.
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export" }).click();
  const file = await (await download).path();
  expect(JSON.parse(readFileSync(file, "utf8")).schema).toBe("repoguardian-report/1");
  await page.getByRole("link", { name: "All reports" }).click();
  await page.getByLabel("Report file").setInputFiles({ name: "report.json", mimeType: "application/json", buffer: readFileSync(file) });
  await expect(page.getByText("Imported from a file.")).toBeVisible();
  await page.getByRole("button", { name: "Delete" }).click();
  await page.getByRole("dialog", { name: "Delete this report?" }).getByRole("button", { name: "Delete" }).click();
  await expect(page).toHaveURL(/\/history$/);
});

test("a wrong file is refused with a reason and nothing is saved", async ({ page }) => {
  await page.goto("/history");
  const rows = page.locator("main li");
  await expect(rows.first()).toBeVisible();
  const before = await rows.count();
  const send = (text: string) => page.getByLabel("Report file").setInputFiles({ name: "x.json", mimeType: "application/json", buffer: Buffer.from(text) });
  await send("not json");
  await expect(page.getByRole("alert").filter({ hasText: "cannot be read" })).toBeVisible();
  await send('{"hello": 1}');
  await expect(page.getByRole("alert").filter({ hasText: "not a RepoGuardian report" })).toBeVisible();
  await expect(rows).toHaveCount(before);
});

test("connection problems say what happened and what to do", async ({ page }) => {
  const cases = [
    [404, "GITHUB_NOT_FOUND", "This repository was not found. Check the spelling."],
    [429, "GITHUB_RATE_LIMITED", "GitHub's request limit is used up. Try again in about 12 minutes."],
    [502, "GITHUB_UNREACHABLE", "Could not reach GitHub. Check the internet connection and try again."]
  ] as const;
  await page.goto("/");
  await page.getByRole("button", { name: /^Repository:/ }).click();
  await page.getByRole("button", { name: "Connect a repository" }).click();
  const dialog = page.getByRole("dialog", { name: "Connect a repository" });
  await dialog.getByLabel("GitHub repository").fill("https://gitlab.com/some/project");
  await dialog.getByRole("button", { name: "Connect and analyze" }).click();
  await expect(dialog.getByRole("alert")).toContainText("github.com link");
  for (const [status, code, detail] of cases) {
    await page.route("**/api/v5/repositories/analyze", (route) => route.fulfill({ status, contentType: "application/json", headers: { "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "*" }, body: JSON.stringify({ detail, code }) }), { times: 2 });
    await dialog.getByLabel("GitHub repository").fill("someone/project");
    await dialog.getByRole("button", { name: "Connect and analyze" }).click();
    await expect(dialog.getByRole("alert")).toHaveText(detail);
    await page.unroute("**/api/v5/repositories/analyze");
  }
});
