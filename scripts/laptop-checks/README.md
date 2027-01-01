# Checks of the running app on a laptop

These scripts were used to check RepoGuardian by hand on Windows with real Chrome and real Ollama, and to record the preview video. CI does not run them. The normal tests are in `backend/tests`, `hdr-skill/tests`, `frontend/tests/e2e` and `mcp-server`.

They expect the app on ports 3000 and 8000, the packages of `frontend/` and, for HDR, Ollama. Several of them use fixed paths: copy this folder to `claude-final` in the project folder and start them from the project folder.

| File | What it does |
| --- | --- |
| `walk-final.mjs` | Uses every RHD feature like a person and writes `results.json` with a screenshot for each |
| `walk.mjs`, `walk-fixed.mjs` | Earlier versions of it, kept for reference |
| `hdrwalk.mjs` | The HDR part. It changes only HDR's local clone of the test repository |
| `merge.mjs` | Puts the results of parallel runs together |
| `film.mjs`, `cut.py` | Record the preview video and cut it |
| `hand.mjs`, `line.mjs`, `send.mjs`, `health.mjs`, `check/` | Small checks of one behavior each |
| `regex_proof.py`, `fixed_check.py` | Compare the old and the new search in HDR that once froze the app |
| `hdr-again.sh`, `hdr-and-tests.sh` | Run HDR and the backend tests together (Git Bash). They rename or overwrite results in `claude-final` |

Only the first line of the two `.sh` files differs from the laptop: a personal folder path was removed.
