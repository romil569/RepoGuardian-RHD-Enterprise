"""Runs HDR on the 10 bugs and writes results.json and RESULTS.md.

    python bench.py <app folder> <output folder> [--model M] [--num-ctx N] [--think] [--only ID,ID] [--practice]

In this separate test repository the script itself gives the approvals. In the app only the person can.
"""
import argparse, json, platform, subprocess, sys, tempfile, threading, time, traceback, urllib.request, os, shutil
from pathlib import Path

sys.dont_write_bytecode = True
p = argparse.ArgumentParser(); p.add_argument("app"); p.add_argument("out"); p.add_argument("--model", default="qwen3.5:9b"); p.add_argument("--num-ctx", type=int, default=0)
p.add_argument("--think", action="store_true"); p.add_argument("--only", default=""); p.add_argument("--practice", action="store_true"); p.add_argument("--fresh", action="store_true"); p.add_argument("--minutes", type=int, default=20); p.add_argument("--fake", default=""); p.add_argument("--mode", choices=["fast", "careful"], default="careful")
a = p.parse_args()
sys.path[:0] = [str(Path(a.app).resolve() / "backend"), str(Path(__file__).resolve().parent)]
os.environ["PATH"] = str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"]  # so that `python` has pytest
from app.services.hdr_engine import Engine, OllamaModel  # noqa: E402
from app.services.hdr_fast import FastEngine  # noqa: E402
from app.services.hdr_tools import HDR  # noqa: E402
if a.fresh:
    import fresh as repo
elif a.practice:
    import practice as repo
else:
    import testrepo as repo

out = Path(a.out).resolve(); out.mkdir(parents=True, exist_ok=True)
box = Path(tempfile.mkdtemp(prefix="hdr-gate3-"))
clone, handoff = repo.make(box / "box", HDR.checksum)
log = (out / "log.txt").open("w", encoding="utf-8")
T0 = time.monotonic()
def say(text):
    line = f"[{time.monotonic() - T0:7.1f}s] {text}"; print(line, flush=True); log.write(line + "\n"); log.flush()

class Logged(OllamaModel):
    def ask(self, messages, schema, alive):
        started = time.monotonic()
        log.write("\n>>> " + messages[-1]["content"][-3500:] + "\n"); log.flush()
        try:
            answer = super().ask(messages, schema, alive)
        except Exception as exc:
            log.write(f"!!! {type(exc).__name__}: {exc}\n"); raise
        log.write(f"<<< ({time.monotonic() - started:.1f}s) {json.dumps(answer, ensure_ascii=False)}\n"); log.flush()
        return answer

a.num_ctx = a.num_ctx or (FastEngine.context if a.mode == "fast" else 16384); FastEngine.context = a.num_ctx
model = Logged(a.model, num_ctx=a.num_ctx, num_predict=FastEngine.answer if a.mode == "fast" else 3000, think=a.think)
def unload():
    body = json.dumps({"model": a.model, "keep_alive": 0}).encode()
    urllib.request.build_opener(urllib.request.ProxyHandler({})).open(urllib.request.Request("http://127.0.0.1:11434/api/generate", data=body, headers={"Content-Type": "application/json"}), timeout=60).read()
load = {}
if not a.fake:
    unload(); time.sleep(2); t = time.monotonic()
    model.ask([{"role": "user", "content": "Answer with JSON: ready is true."}], {"type": "object", "properties": {"ready": {"type": "boolean"}}, "required": ["ready"]}, lambda: None)
    load = {"connect_seconds": round(time.monotonic() - t, 1), "load_seconds": round(model.stats["load_seconds"], 1)}; model.stats.update({k: 0 for k in model.stats}); say(f"model ready {load}")
gpu = {"used_mb": 0, "total_mb": 0, "name": ""}; ps = {}; done_flag = threading.Event()
def watch():
    while not done_flag.wait(3):
        try:
            row = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total,name", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10).stdout.strip().split(", ")
            gpu.update(used_mb=max(gpu["used_mb"], int(row[0])), total_mb=int(row[1]), name=row[2])
        except (OSError, ValueError, IndexError, subprocess.SubprocessError): pass
        try:
            for item in json.load(urllib.request.build_opener(urllib.request.ProxyHandler({})).open("http://127.0.0.1:11434/api/ps", timeout=5))["models"]:
                ps.update(name=item["name"], size=item["size"], size_vram=item["size_vram"], context=item.get("context_length"))
        except (OSError, ValueError, KeyError): pass
threading.Thread(target=watch, daemon=True).start()

if a.fake:
    import importlib; model = importlib.import_module(a.fake).make()
engine = (FastEngine if a.mode == 'fast' else Engine)(handoff, clone, model, emit=lambda kind, data: say(f"{kind} {data}"), finding_seconds=a.minutes * 60)
engine.begin()
bugs = {bug["id"]: bug for bug in repo.BUGS}
for item in engine.scan():  # the file check gives its own IDs
    for key in list(bugs):
        if item["file"].endswith(key): bugs[item["id"]] = bugs.pop(key)
say(f"file check found: {[(i['id'], i['file'], i['line']) for i in engine.scan()]}")
started = time.monotonic(); sort_times = {}; keep = engine._sort
def timed(item, findings):
    t = time.monotonic(); row = keep(item, findings); sort_times[item["id"]] = time.monotonic() - t; return row
engine._sort = timed
plan = engine.plan(); plan_seconds = round(time.monotonic() - started, 1); say(f"plan took {plan_seconds}s")
rows = []
base = repo.git(clone, "rev-parse", "HEAD").strip()
for entry in sorted(plan["findings"], key=lambda e: list(bugs).index(e["id"]) if e["id"] in bugs else 99):
    name, bug = entry["id"], bugs.get(entry["id"])
    if not bug or (a.only and name not in a.only.split(",")): continue
    row = {"id": name, "what": bug["what"], "category": entry["category"], "file": entry["file"], "line": entry["line"], "reason": entry["reason"], "plan_seconds": round(sort_times[name], 1), "correct": False, "status": "NOT FIXABLE" if entry["category"] != "FIXABLE" else ""}
    if entry["category"] == "FIXABLE":
        t = time.monotonic(); say(f"--- {name}: {bug['what']}")
        try:
            engine.approve([name], run_tests=True)
            result = engine.fix(name)
            if result["status"] == "WAITING": engine.approve_commit(name)
        except Exception as exc:
            result = {"status": "ERROR", "reason": f"{type(exc).__name__}: {exc}"}; log.write(traceback.format_exc())
        row.update(status="COMMITTED" if result["status"] == "WAITING" else result["status"], why=result.get("reason", "")[:400], fix_seconds=round(time.monotonic() - t, 1))
        state = HDR.read(handoff.parent / "state.json", "state")["work"].get(name, {})
        if row["status"] == "COMMITTED":
            repo.git(clone, "switch", "-q", state["branch"])
            row["doubted"] = "second check by the model doubted" in str(result.get("risk")); row["correct"], row["diff"], row["attempts"] = repo.hidden(clone, bug, sys.executable), state["diff"], state["attempts"] + 1
            repo.git(clone, "switch", "-q", "main")
    row["seconds"] = round(row["plan_seconds"] + row.get("fix_seconds", 0), 1)
    say(f"=== {name}: {row['status']}, hidden test {'PASS' if row['correct'] else 'no'}{', shown with a doubt' if row.get('doubted') else ''}, {row['seconds']} s"); rows.append(row)
    clean = not repo.git(clone, "status", "--porcelain").strip() and repo.git(clone, "rev-parse", "main").strip() == base
    if not clean: say("WARNING: the clone is not clean, or main moved")
ok, text = engine.step("report"); say(text[:300])
done_flag.set()
if (handoff.parent / "hdr-report.md").exists(): shutil.copy(handoff.parent / "hdr-report.md", out / "hdr-report.md")
st = getattr(model, "stats", {}) or {}; n = max(1, st.get("calls", 1)); mean = lambda key: round(sum(r.get(key, 0) for r in rows) / max(1, len(rows)), 1)
speed = {"mode": a.mode, **load, "gpu_percent": round(100 * ps["size_vram"] / ps["size"]) if ps.get("size") else None, "model_gb": round(ps.get("size", 0) / 1e9, 1), "first_word_seconds": round(st.get("first_word_seconds", 0) / n, 2), "words_per_second": round(st.get("tokens", 0) * 0.75 / max(0.1, st.get("write_seconds", 0)), 1), "tokens_per_second": round(st.get("tokens", 0) / max(0.1, st.get("write_seconds", 0)), 1), "plan_seconds_all": plan_seconds, "seconds_per_bug": mean("seconds"), "slowest": max([r["seconds"] for r in rows] or [0]), "wrong_but_passed": sum(r["status"] == "COMMITTED" and not r["correct"] for r in rows)}
total = {"speed": speed, "model": a.model, "think": a.think, "num_ctx": a.num_ctx, "pc": platform.platform(), "gpu": gpu, "ollama_ps": ps, "stats": getattr(model, "stats", {}), "minutes": round((time.monotonic() - T0) / 60, 1), "main_untouched": repo.git(clone, "rev-parse", "main").strip() == base, "correct": sum(r["correct"] for r in rows), "of": len(rows), "rows": rows, "box": str(box)}
(out / "results.json").write_text(json.dumps(total, indent=1, ensure_ascii=False), encoding="utf-8")
lines = [f"# {total['correct']} of {total['of']} correct", "", f"Model {a.model}, think {a.think}, context {a.num_ctx}, {total['minutes']} minutes", f"SPEED {speed}", f"GPU {gpu}", f"Ollama {ps}", f"Calls {total['stats']}", "", "| ID | Bug | Status | Hidden test | Seconds |", "| --- | --- | --- | --- | --- |"]
lines += [f"| {r['id']} | {r['what']} | {r['status']} | {'pass' if r['correct'] else 'no'} | {r['seconds']} |" for r in rows]
for r in rows: lines += ["", f"## {r['id']}: {r['what']}", f"{r['category']} {r['file']}:{r['line']}. {r['reason']}", r.get("why", ""), "```diff", r.get("diff", ""), "```"]
(out / "RESULTS.md").write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines[:10 + len(rows)]))
