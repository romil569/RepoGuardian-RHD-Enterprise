import { createHash } from "node:crypto";
import { readdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";

test.describe.configure({ mode: "serial" });

test("report only by default, and the choice can change", async ({ page }) => {
  await page.goto("/");
  const card = page.getByRole("region", { name: "Fix findings with HDR" });
  await expect(card.getByRole("button", { name: "Report only" })).toHaveAttribute("aria-pressed", "true");
  await card.getByRole("button", { name: "Report + Fix" }).click();
  await expect(card).toContainText("prepared for HDR automatically");
  await page.reload();
  await expect(card.getByRole("button", { name: "Report + Fix" })).toHaveAttribute("aria-pressed", "true");
  await card.getByRole("button", { name: "Report only" }).click();
  await expect(card.getByRole("button", { name: "Report only" })).toHaveAttribute("aria-pressed", "true");
});

test("send a finished report, copy the command, and read what HDR reports", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.goto("/fixes");
  // Another test may have sent a report before, or may be analyzing right now.
  let sent = "";
  await expect(async () => {
    const answer = page.waitForResponse((response) => response.url().endsWith("/hdr/handoff") && response.request().method() === "POST");
    await page.getByRole("button", { name: "Send to HDR" }).click({ timeout: 3_000 });
    const response = await answer;
    expect(response.ok()).toBe(true);
    sent = ((await response.json()) as { handoff: { id: string } }).handoff.id;
  }).toPass({ timeout: 30_000 });
  const start = page.getByRole("region", { name: "Use Claude Code instead" });
  await expect(start).toContainText("RepoGuardian cannot start that itself");
  await start.getByText("Show the steps").click();
  await expect(start).toContainText(sent); // the command of this report, not of an older one
  await start.getByRole("button", { name: "Copy the HDR command" }).click();
  await expect(start.getByRole("button", { name: "Copied" })).toBeVisible();
  const command = await page.evaluate(() => navigator.clipboard.readText());
  const file = /^claude "\/hdr:fix (.+\/handoff\.json)" --plugin-dir "[^"]+hdr-skill" --add-dir "[^"]+"$/.exec(command)?.[1];
  expect(file).toBeTruthy();
  await expect(page.getByText("Waiting for HDR").first()).toBeVisible();

  const handoff = JSON.parse(readFileSync(file as string, "utf8")) as { handoff_id: string; checksum: string; findings: { id: string }[] };
  const [first, second, third] = handoff.findings;
  const commit = createHash("sha1").update("x").digest("hex");
  const row = { source: "RHD", reason: "<b>Cause</b> found", file: "a.py", line: 3 };
  const result = path.join(path.dirname(file as string), "hdr-result.json");
  writeFileSync(result, JSON.stringify({ schema: "repoguardian-hdr-result/1", handoff_id: handoff.handoff_id, handoff_checksum: handoff.checksum, stage: "DONE", updated_at: new Date().toISOString(), warnings: ["The code changed after the report."], findings: [
    { ...row, id: first.id, category: "FIXABLE", status: "FIXED", commit, branch: "hdr/one", test: { before_exit: 1, after_exit: 0, suite_after_exit: 0, before_summary: "1 failed", after_summary: "1 passed" } },
    { ...row, id: second.id, category: "FIXABLE", status: "FIXED" },
    { ...row, id: third.id, category: "NOT_IN_CODE", status: "PLANNED" }
  ] }));
  await page.getByRole("button", { name: "Update status" }).click();
  await expect(page.getByText("Changed locally, tests pass")).toHaveCount(1);
  await expect(page.getByText("Claimed, but not proven")).toHaveCount(1);
  await expect(page.getByText("Not in this code")).toHaveCount(1);
  await expect(page.getByText("<b>Cause</b> found").first()).toBeVisible();
  await expect(page.getByText("The code changed after the report.")).toBeVisible();

  writeFileSync(result, "{broken");
  await page.getByRole("button", { name: "Update status" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "result file is damaged" })).toBeVisible();
  expect(readdirSync(path.dirname(file as string)).sort()).toEqual(["handoff.json", "hdr-result.json"]);
});
