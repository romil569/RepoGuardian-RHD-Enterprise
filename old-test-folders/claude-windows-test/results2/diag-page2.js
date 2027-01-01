const { chromium } = require(process.argv[2] + "/node_modules/@playwright/test");
(async () => {
  const b = await chromium.launch({ channel: "chrome" });
  for (const host of ["127.0.0.1", "localhost"]) for (const path of ["/", "/issues"]) {
    const page = await b.newPage(); let refused = 0; const api = [];
    page.on("response", r => { if (r.url().includes("/_next/") && r.status() === 403) refused++; if (r.url().includes(":8000")) api.push(r.status()); });
    await page.goto(`http://${host}:3000${path}`, { waitUntil: "load" }); await page.waitForTimeout(6000);
    console.log(`\n== ${host}${path}: scripts refused ${refused}, calls to the API ${api.length} ${JSON.stringify([...new Set(api)])}\n` + (await page.innerText("body")).replace(/\s+/g, " ").slice(0, 450));
    await page.screenshot({ path: `${process.argv[3]}/page2-${host}${path === "/" ? "-home" : "-issues"}.png` });
    await page.close();
  }
  await b.close();
})();
