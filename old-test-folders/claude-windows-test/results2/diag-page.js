// Opens the running app at both local addresses and lists refused files and what the page shows.
const { chromium } = require(process.argv[2] + "/node_modules/@playwright/test");
(async () => {
  for (const channel of [undefined, "chrome"]) for (const host of ["127.0.0.1", "localhost"]) {
    let b; try { b = await chromium.launch({ channel }); } catch (e) { console.log(channel, "not available:", e.message.split("\n")[0]); break; }
    const page = await b.newPage(), bad = [], errs = [];
    page.on("response", r => r.status() >= 400 && bad.push(r.status() + " " + new URL(r.url()).pathname));
    page.on("pageerror", e => errs.push(e.message.slice(0, 160)));
    const t = Date.now(); await page.goto(`http://${host}:3000/`, { waitUntil: "load", timeout: 40000 });
    const shown = await page.getByText("psf/requests").first().waitFor({ timeout: 15000 }).then(() => true, () => false);
    console.log(`${channel ?? "chromium"} ${host}: repository shown=${shown} after ${Date.now() - t}ms, refused=${JSON.stringify(bad)}, page errors=${JSON.stringify(errs)}`);
    if (host === "127.0.0.1") await page.screenshot({ path: process.argv[3] + `/page-${channel ?? "chromium"}.png` });
    await b.close();
  }
})();
