// node merge.mjs <main folder> <folder> <folder> ... : puts the results and screenshots of parallel runs into the main folder.
import { copyFileSync, existsSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
const [, , main, ...others] = process.argv;
const file = path.join(main, "results.json");
const rows = existsSync(file) ? JSON.parse(readFileSync(file, "utf8")) : [];
for (const folder of others) {
  for (const row of JSON.parse(readFileSync(path.join(folder, "results.json"), "utf8"))) {
    const old = rows.findIndex((r) => r.part === row.part && r.feature === row.feature);
    if (old >= 0) rows[old] = row; else rows.push(row);
  }
  for (const name of readdirSync(folder)) if (name.endsWith(".png")) copyFileSync(path.join(folder, name), path.join(main, name));
}
writeFileSync(file, JSON.stringify(rows, null, 1));
const n = (s) => rows.filter((r) => r.state === s).length;
console.log(`${rows.length} features: ${n("PASS")} PASS, ${n("FAIL")} FAIL`);
for (const r of rows) console.log(`${r.state} | ${r.part} / ${r.feature} | ${r.seconds} s | ${r.result}`);
