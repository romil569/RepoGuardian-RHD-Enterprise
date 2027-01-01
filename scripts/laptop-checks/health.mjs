// Asks /health twice a second until the file given ends; prints slow or missing answers.
import { existsSync } from "node:fs"; const stop = process.argv[2]; let n = 0, bad = 0, worst = 0, slow = 0;
while (!existsSync(stop) && n < 1300) { const t = Date.now(); try { const r = await fetch("http://127.0.0.1:8000/health", { signal: AbortSignal.timeout(5000) }); if (!r.ok) throw new Error(r.status); } catch (e) { bad++; console.log(new Date().toLocaleTimeString(), "NO ANSWER", e.message); } const d = Date.now() - t; worst = Math.max(worst, d); if (d > 1000) slow++; n++; await new Promise((r) => setTimeout(r, 500)); }
console.log(`/health asked ${n} times: ${bad} without answer, ${slow} slower than 1 s, slowest ${worst} ms`);
