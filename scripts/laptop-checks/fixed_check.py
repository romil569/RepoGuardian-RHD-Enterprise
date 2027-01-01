import sys, time; sys.path.insert(0, "backend")
from types import SimpleNamespace as N
from app.services.hdr_engine import Engine
e = N(space=N(text=lambda f: "def half(x):\n    return x\n"))
for r in ["The function validate_authentication_token raises an unhandled exception after the latest update.", "The functions `half` and other_name are not defined in this file.", "double is not defined in this file."]:
    t = time.perf_counter(); print(Engine._contradiction(e, {"file": "a.py", "reason": r}), f"{time.perf_counter()-t:.4f} s")
