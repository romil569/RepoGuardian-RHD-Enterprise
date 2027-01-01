"""Runs bench.py for several models, one after the other, and prints one table.

    python compare.py <app folder> <output folder> [--practice] MODEL[=mode] ...    e.g. qwen3.5:4b=fast qwen3.5:9b=careful
"""
import json, subprocess, sys
from pathlib import Path
practice, fresh = "--practice" in sys.argv, "--fresh" in sys.argv
app, out, *runs = [arg for arg in sys.argv[1:] if arg not in {"--practice", "--fresh"}]
rows = []
for run in runs:
    model, _, mode = run.partition("="); mode = mode or "fast"
    place = Path(out) / f"{'practice-' if practice else 'fresh-' if fresh else ''}{model.replace(':', '-').replace('/', '-')}-{mode}"
    with subprocess.Popen([sys.executable, str(Path(__file__).with_name("bench.py")), app, str(place), "--model", model, "--mode", mode, *(["--practice"] if practice else ["--fresh"] if fresh else [])], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace") as job:
        for line in job.stdout:
            if "===" in line or "Error" in line or "plan took" in line: print(line.rstrip(), flush=True)
    try: rows.append((model, mode, json.loads((place / "results.json").read_text(encoding="utf-8"))))
    except OSError: print(f"{model} {mode}: no result, see {place}")
print("| Model | Mode | Loaded GB | GPU % | Load s | First word s | Tokens/s | Plan s | Per bug s | Slowest s | Correct | Wrong but passed |\n|---|---|---|---|---|---|---|---|---|---|---|---|")
for model, mode, r in rows:
    s = r["speed"]; print(f"| {model} | {mode} | {s['model_gb']} | {s['gpu_percent']} | {s['load_seconds']} | {s['first_word_seconds']} | {s['tokens_per_second']} | {s['plan_seconds_all']} | {s['seconds_per_bug']} | {s['slowest']} | {r['correct']}/{r['of']} | {s['wrong_but_passed']} |")
