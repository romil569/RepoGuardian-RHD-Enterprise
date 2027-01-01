import re, sys, time, subprocess
OLD = r"((?:[`'\"]?\w+[`'\"]?(?:\(\))?(?:, and |, | and )?)+) (?:is|are|was|were) (?:not|never) defined"
NAME = r"[`'\"]?\w+[`'\"]?(?:\(\))?"
NEW = rf"((?:{NAME}(?:, and |, | and ))*{NAME}) (?:is|are|was|were) (?:not|never) defined"
if len(sys.argv) > 1:
    t = time.perf_counter(); re.search(OLD if sys.argv[1] == "old" else NEW, sys.argv[2]); print(f"{time.perf_counter()-t:.4f}"); sys.exit()
def run(which, text):
    try: return subprocess.run([sys.executable, __file__, which, text], capture_output=True, text=True, timeout=6).stdout.strip() + " s"
    except subprocess.TimeoutExpired: return "no answer after 6 s"
for n in (16, 20, 24, 28, 60): print(f"one word of {n:2} letters: old {run('old', 'x'*n + ' crashes')}, new {run('new', 'x'*n + ' crashes')}")
real = "The function validate_authentication_token raises an unhandled exception after the latest update."
print("ordinary sentence:   old", run("old", real), " new", run("new", real)); print("5000 letters, new:", run("new", "x"*5000)); print("300 names, new:", run("new", "name_of_it, "*300))
for s in ["`foo` is not defined", "The names foo, bar, and baz are not defined here", "'load_user()' was never defined", "foo() and bar() are not defined", "helper is defined", "MAX_SIZE and limit were not defined in x.py", "uses \"abc\" and `d` which are not defined"]:
    a, b = re.search(OLD, s), re.search(NEW, s); print("same" if (a and a[1]) == (b and b[1]) else "DIFFERENT", repr(s), "->", b and b[1])
