import json, re, sqlite3, zipfile, hashlib
from pathlib import Path
here = Path(__file__).resolve().parent
db = sqlite3.connect(f"file:{(here / 'scan4.db').as_posix()}?mode=ro", uri=True)
print("integrity", db.execute("pragma integrity_check").fetchone()[0])
q = lambda s, *a: db.execute(s, a).fetchone()[0]
for i, name, state in db.execute("select id, full_name, sync_state from repositories order by id").fetchall():
    cov = (json.loads(state) if state else {}).get("coverage", {})
    print(name, "| open issues", q("select count(*) from issues where repository_id=? and state='OPEN'", i), "| open PRs", q("select count(*) from pull_requests where repository_id=? and state='OPEN'", i),
          "| with files", q("select count(*) from pull_requests where repository_id=? and state='OPEN' and files is not null and files != 'null'", i), "| releases", q("select count(*) from releases where repository_id=?", i),
          "| commits", q("select count(*) from commits where repository_id=?", i), "| open limit hit", [k for k, v in cov.items() if v.get("open_limit_reached")], "| release limit hit", cov.get("releases", {}).get("limit_reached"))
print("jobs", db.execute("select status, count(*) from deployment_jobs group by status").fetchall())
db.close()
want = {"repo", "languages", "issues_open", "pulls_open", "releases", "commits", "pulls_closed", "counts", "pull_files"}
for folder in [here / "truth" / "Textualize__rich"]:
    d = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in folder.glob("*.json")}
    print(folder.name, "missing", sorted(want - set(d)) or "none", {k: len(v) for k, v in d.items() if k not in ("repo", "counts")}, "issues without PRs", sum("pull_request" not in x for x in d.get("issues_open", [])), d.get("counts"))
target = here / "gate4d-data.zip"
with zipfile.ZipFile(target, "x", zipfile.ZIP_DEFLATED) as z:
    for p in [here / "scan4.db", *sorted((here / "truth" / "Textualize__rich").rglob("*.json"))]: z.write(p, p.relative_to(here).as_posix())
with zipfile.ZipFile(target) as z:
    print("zip test", z.testzip(), "files", len(z.namelist()))
    loose = re.compile(rb"gho_|ghp_|github_pat_"); full = re.compile(rb"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{50,})")
    for n in z.namelist():
        data = z.read(n); a, b = len(loose.findall(data)), len(full.findall(data))
        if a or b: print("token words", n, a, "full-length tokens", b)
print("token check done"); print("size", target.stat().st_size, "sha256", hashlib.sha256(target.read_bytes()).hexdigest())
