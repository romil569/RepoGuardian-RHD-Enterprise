import { existsSync } from "node:fs";
import { defineConfig, devices } from "@playwright/test";

// The tests run against the real API with a synthetic repository. They never contact GitHub.
const python = [process.env.PYTHON, "../backend/.venv/bin/python", "../backend/.venv/Scripts/python.exe"].find((path) => path && existsSync(path)) ?? "python";
const chrome = process.env.PLAYWRIGHT_CHROME;
// E2E_BUILT=1 tests the production build. Build it first with NEXT_PUBLIC_API_URL=http://127.0.0.1:8010.
const serve = process.env.E2E_BUILT ? "start" : "dev";

export default defineConfig({
  testDir: "./tests/e2e",
  globalSetup: "./tests/e2e/setup.ts",
  timeout: 45_000,
  expect: { timeout: 10_000 },
  workers: 2,
  reporter: [["list"]],
  use: {
    baseURL: "http://127.0.0.1:3100",
    trace: "retain-on-failure",
    launchOptions: chrome ? { executablePath: chrome } : {}
  },
  webServer: [
    { command: `"${python}" ../backend/tests/e2e_server.py 8010`, url: "http://127.0.0.1:8010/health", timeout: 60_000 },
    { command: `npm run ${serve} -- --hostname 127.0.0.1 --port 3100`, url: "http://127.0.0.1:3100", timeout: 90_000, env: { NEXT_PUBLIC_API_URL: "http://127.0.0.1:8010" } }
  ],
  projects: [
    { name: "desktop", testIgnore: /clicks|deck/, use: { ...devices["Desktop Chrome"], viewport: { width: 1366, height: 768 } } },
    { name: "wide", testMatch: /layout/, use: { ...devices["Desktop Chrome"], viewport: { width: 1920, height: 1080 } } },
    { name: "tablet", testMatch: /layout/, use: { ...devices["Desktop Chrome"], viewport: { width: 820, height: 1180 }, hasTouch: true } },
    { name: "phone", testMatch: /layout|states/, use: { ...devices["Pixel 7"] } },
    ...(["light", "dark"] as const).flatMap((theme) => [
      { name: `clicks-desktop-${theme}`, testMatch: /clicks/, use: { ...devices["Desktop Chrome"], viewport: { width: 1366, height: 768 } } },
      { name: `clicks-phone-${theme}`, testMatch: /clicks/, use: { ...devices["Pixel 7"] } }
    ]),
    // The app runs one HDR session at a time, so these tests wait until nothing else presses its buttons.
    { name: "deck", testMatch: /deck/, dependencies: ["desktop", "phone", "clicks-desktop-light", "clicks-desktop-dark", "clicks-phone-light", "clicks-phone-dark"], use: { ...devices["Desktop Chrome"], viewport: { width: 1366, height: 768 } } }
  ]
});
