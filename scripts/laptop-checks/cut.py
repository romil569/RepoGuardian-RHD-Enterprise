"""film.json + frames -> master.mp4 (no captions yet) and cut.json with the captions and speeds in the time of the new video.
python cut.py <out folder> [ffmpeg]"""
import json, subprocess, sys
from pathlib import Path
out = Path(sys.argv[1]); ff = sys.argv[2] if len(sys.argv) > 2 else "ffmpeg"
film = json.loads((out / "film.json").read_text()); marks, frames = film["marks"], film["frames"]
clock, new, spans, captions, speeds = "show", 0.0, [], [], []
for one, after in zip(marks, marks[1:]):
    if one["kind"] == "caption": captions.append([round(new, 3), one["caption"]])
    if one["kind"] in ("show", "wait", "cut"): clock, target = one["kind"], one.get("seconds")
    if one["kind"] == "wait":  # until the next "show", captions never change inside a wait
        real = next(m["at"] for m in marks if m["at"] >= one["at"] and m["kind"] == "show") - one["at"]; rate = max(1, real / target)
    length = after["at"] - one["at"]
    if clock == "cut" or length <= 0: continue
    k = rate if clock == "wait" else 1
    if k > 1.15: speeds.append([round(new, 3), round(new + length / k, 3), round(k, 1)])
    spans.append((one["at"], after["at"], new, k)); new += length / k
keep = []
for a, z, start, k in spans:
    before = [f for t, f in frames if t <= a][-1:] or [frames[0][1]]; keep.append((start, before[0])); last = start
    for t, f in frames:
        if a < t < z and (at := start + (t - a) / k) - last >= 1 / 62: keep.append((at, f)); last = at
lines = []
for (t, f), (u, _) in zip(keep, keep[1:] + [(new, "")]): lines += [f"file 'frames/{f}'", f"duration {max(u - t, .001):.5f}"]
(out / "list.txt").write_text("\n".join(lines + [f"file 'frames/{keep[-1][1]}'"])); (out / "cut.json").write_text(json.dumps({"length": new, "captions": captions, "speeds": speeds}, indent=1))
subprocess.run([ff, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", "list.txt", "-t", f"{new:.3f}", "-vf", "fps=30,scale=1920:1080:in_range=pc:out_range=tv,format=yuv420p", "-c:v", "libx264", "-crf", "15", "-preset", "medium", "master.mp4"], cwd=out, check=True)
print(round(new, 1), "s,", len(keep), "frames kept,", round((out / "master.mp4").stat().st_size / 1e6, 1), "MB", speeds)
