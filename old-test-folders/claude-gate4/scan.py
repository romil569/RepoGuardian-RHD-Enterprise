"""Gate 4: scans public repositories with the app's own code and saves GitHub's own data beside it. Reads only."""
import json, os, subprocess, sys, threading, time, traceback
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
os.environ["DATABASE_URL"] = f"sqlite:///{(HERE / 'scan.db').as_posix()}"
os.environ["AI_PROVIDER_MODE"] = "deterministic"  # no model, so no GPU
sys.path.insert(0, str(HERE / "backend"))
import app.db.models  # noqa: E402,F401
from app.db.models import PullRequest, Repository  # noqa: E402
from app.db.session import Base, SessionLocal, engine  # noqa: E402
from app.services.github_sync import connect_repository  # noqa: E402
from app.services.serverless_jobs import advance_rhd_job, create_analysis_job  # noqa: E402

REPOS = ["httpie/cli", "expressjs/express", "psf/requests", "marshmallow-code/marshmallow", "pallets/click", "tj/commander.js", "sharkdp/fd", "spf13/cobra", "sinatra/sinatra"]
TRUTH = set(REPOS[-5:])
START, LOCK, calls, errors = time.monotonic(), threading.Lock(), [0], []


def say(text):
    with LOCK:
        print(f"[{time.monotonic() - START:6.0f}s] {text}", flush=True)


def gh(path):
    """One GET through the gh sign-in. No -f or -X is ever passed, so nothing can be written."""
    for attempt in range(4):
        done = subprocess.run(["gh", "api", path], capture_output=True, text=True, encoding="utf-8", timeout=90)
        if done.returncode == 0:
            return json.loads(done.stdout)
        if attempt == 3 or "HTTP 404" in done.stderr:
            raise RuntimeError(f"{path}: {done.stderr.strip()[:200]}")
        time.sleep(65 if "rate limit" in done.stderr.lower() else 3 * (attempt + 1))


def budget():
    core = gh("rate_limit")["resources"]["core"]
    if core["remaining"] < 300:
        wait = max(5, core["reset"] - time.time() + 5)
        say(f"{core['remaining']} requests left, waiting {wait:.0f}s"); time.sleep(wait)


def get(path):
    with LOCK:
        calls[0] += 1; check = calls[0] % 25 == 1
    if check: budget()
    return gh(path)


def pages(path, most=1000):
    rows = []
    for number in range(1, most + 1):
        part = get(f"{path}{'&' if '?' in path else '?'}per_page=100&page={number}")
        rows += part
        if len(part) < 100: break
    return rows


def truth(name):
    folder = HERE / "truth" / name.replace("/", "__"); folder.mkdir(parents=True, exist_ok=True)
    base = f"repos/{name}"
    def pull_files():
        with SessionLocal() as db:
            repo = db.query(Repository).filter(Repository.full_name.ilike(name)).one()
            numbers = [row.github_pr_number for row in db.query(PullRequest).filter_by(repository_id=repo.id, state="OPEN") if row.files is not None]
        return {n: [{k: f.get(k) for k in ("filename", "status", "additions", "deletions")} for f in pages(f"{base}/pulls/{n}/files")] for n in sorted(numbers)}
    def counts():
        return {q: get("search/issues?per_page=1&q=" + quote(f"repo:{name} {q}"))["total_count"] for q in ("is:issue is:open", "is:issue is:closed", "is:pr is:open", "is:pr is:merged")}
    jobs = {"issues_open": lambda: pages(f"{base}/issues?state=open"), "pulls_open": lambda: pages(f"{base}/pulls?state=open"), "counts": counts, "repo": lambda: get(base), "languages": lambda: get(f"{base}/languages"),
            "releases": lambda: get(f"{base}/releases?per_page=100"), "commits": lambda: pages(f"{base}/commits", 3), "pulls_closed": lambda: pages(f"{base}/pulls?state=closed&sort=updated&direction=desc", 3), "pull_files": pull_files}
    sizes = {}
    for key, work in jobs.items():
        try:
            data = work(); sizes[key] = data if key == "counts" else len(data)
            (folder / f"{key}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception as exc:
            errors.append(f"truth {name} {key}: {exc}"); say("ERROR " + errors[-1])
    say(f"truth {name} at {datetime.now(UTC):%Y-%m-%dT%H:%M:%SZ}: {sizes}")


Base.metadata.create_all(engine)
threads = []
for name in REPOS:
    began, status, error = time.monotonic(), "ERROR", None
    try:
        budget()
        with SessionLocal() as db:
            repo, _ = connect_repository(db, name)
            job = create_analysis_job(db, repo); db.commit()
            result = {"status": job.status}
            while result["status"] not in {"COMPLETED", "FAILED"}:
                result = advance_rhd_job(db, job.id)
                if result["error"]: say(f"  {name} {result['stage']}: {result['error']}")
            status, error = result["status"], result["error"]
            skipped = [(s["name"], s["result"]) for s in result["stages"] if s["status"] == "SKIPPED"]
            if skipped: say(f"  {name} skipped: {skipped}")
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"; traceback.print_exc()
    say(f"{name} | {status} | {error} | {time.monotonic() - began:.1f}s")
    if name in TRUTH:
        threads.append(threading.Thread(target=truth, args=(name,))); threads[-1].start()
for thread in threads: thread.join()
say(f"done, {calls[0]} truth requests, errors: {errors or 'none'}")
engine.dispose()
