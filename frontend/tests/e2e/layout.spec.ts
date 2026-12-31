import { expect, test } from "@playwright/test";

const pages = [
  ["/", "parcel-tracker"], ["/chat", "Ask RHD about repoguardian-sample/parcel-tracker"], ["/issues", "Issues"], ["/pull-requests", "Pull requests"], ["/releases", "Releases"], ["/architecture", "Code"],
  ["/brief", "Weekly brief"], ["/history", "History"], ["/fixes", "Fixes"], ["/review-queue", "Approvals"], ["/audit-log", "Audit log"], ["/repositories", "Repositories"], ["/settings", "Settings"]
] as const;

for (const theme of ["light", "dark"] as const) {
  test(`pages fit the screen without errors (${theme})`, async ({ page }) => {
    await page.emulateMedia({ colorScheme: theme });
    const errors: string[] = [];
    page.on("console", (message) => message.type() === "error" && errors.push(`${page.url()} ${message.text()}`));
    page.on("pageerror", (error) => errors.push(`${page.url()} ${error.message}`));
    for (const [path, heading] of pages) {
      await page.goto(path);
      await expect(page.locator("h1:visible")).toHaveText(heading);
      await expect(page.locator("main").getByRole("status", { name: "Loading" })).toHaveCount(0);
      const box = await page.evaluate(() => {
        const main = document.querySelector("main") as HTMLElement;
        return { page: document.documentElement.scrollWidth - innerWidth, below: document.documentElement.scrollHeight - innerHeight, main: main.scrollWidth - main.clientWidth, unnamed: [...document.querySelectorAll("button, a[href], input, select, textarea")].filter((item) => !(item.getAttribute("aria-label") || item.getAttribute("title") || item.textContent?.trim() || (item as HTMLInputElement).labels?.length)).map((item) => item.outerHTML.slice(0, 120)) };
      });
      expect(box, path).toEqual({ page: 0, below: 0, main: 0, unnamed: [] });
    }
    expect(errors).toEqual([]);
  });
}

test("text has enough contrast in both themes", async ({ page }) => {
  for (const theme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme: theme });
    for (const path of ["/", "/issues", "/releases", "/history", "/history?report=current", "/settings"]) {
      await page.goto(path);
      await expect(page.locator("main").getByRole("status", { name: "Loading" })).toHaveCount(0);
      const weak = await page.evaluate(() => {
        const parse = (value: string) => (value.match(/[\d.]+/g) ?? []).map(Number);
        const light = (rgb: number[]) => rgb.slice(0, 3).map((c) => c / 255).map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)).reduce((sum, c, i) => sum + c * [0.2126, 0.7152, 0.0722][i], 0);
        const background = (node: Element | null): number[] => {
          for (let item = node; item; item = item.parentElement) {
            const color = parse(getComputedStyle(item).backgroundColor);
            if (color.length === 3 || color[3] === 1) return color;
          }
          return [255, 255, 255];
        };
        return [...document.querySelectorAll("body *")]
          .filter((node) => [...node.childNodes].some((child) => child.nodeType === 3 && child.textContent?.trim()) && (node as HTMLElement).offsetParent && !node.closest(":disabled, svg, option, .sr-only"))
          .map((node) => {
            const [a, b] = [light(parse(getComputedStyle(node).color)), light(background(node))].sort((x, y) => y - x);
            return { text: node.textContent?.trim().slice(0, 40), ratio: Math.round(((a + 0.05) / (b + 0.05)) * 100) / 100 };
          })
          .filter((item) => item.ratio < 4.5);
      });
      expect(weak, `${path} ${theme}`).toEqual([]);
    }
  }
});

test("the menu is reachable on small screens", async ({ page, viewport }) => {
  test.skip((viewport?.width ?? 0) >= 1024, "the sidebar is always visible here");
  await page.goto("/");
  await page.getByRole("button", { name: "Open menu" }).click();
  const menu = page.getByRole("dialog", { name: "Menu" });
  await menu.getByRole("link", { name: "Issues", exact: true }).click();
  await expect(page).toHaveURL(/\/issues$/);
  await expect(menu).toBeHidden();
});

test("sources open in a panel on small screens", async ({ page, viewport }) => {
  test.skip((viewport?.width ?? 0) >= 1280, "sources have their own column here");
  await page.goto("/chat?q=Investigate%20issue%20%239");
  await page.getByRole("button", { name: "Show source 1" }).first().click();
  await expect(page.getByRole("dialog", { name: "Sources" }).getByRole("link").first()).toHaveAttribute("href", /github\.com\/repoguardian-sample/);
});

test("the weekly chart stays in place while a bar is chosen", async ({ page }) => {
  await page.goto("/");
  const bar = page.getByRole("button", { name: /^Week of/ }).first();
  await bar.scrollIntoViewIfNeeded();
  const before = (await bar.boundingBox())!.y;
  await bar.hover();
  await expect(page.getByText(/^Week of .* opened, \d+ closed$/)).toBeVisible();
  expect((await bar.boundingBox())!.y).toBe(before);
});
