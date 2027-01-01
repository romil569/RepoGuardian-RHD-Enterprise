# Windows baseline of the existing app (before any change)

30 December 2026, Windows 11, Python 3.12.10, Node 24.19.0, 16 logical CPUs.
Source: `RepoGuardian-before-gate2-2026-12-30.zip`, SHA256 matches. No source file was edited: after the run, every file still matches the zip. GitHub writes stayed disabled.

| Check | Result | Details | Time |
| --- | --- | --- | --- |
| Ports 8000 and 3000 before start | PASS | both free | - |
| Setup and start (`start-dev.ps1 -Setup -NoBrowser`) | PASS | API and web app both answered. See problem 1 | 56 s |
| `doctor.ps1` | PASS | exit 0, no problem reported | 3 s |
| Analyze romil569/RepoGuardian-Demo | PASS | COMPLETED | 7.7 s |
| 9 GET endpoints | PASS 9/9 | review, issues (14), pull-requests (4), releases (3), readiness, maintenance, brief, architecture, report.md | up to 0.03 s each |
| 10 web pages | PASS 10/10 | all returned 200 | first load up to 0.61 s, then up to 0.06 s |
| HDR state | PASS | available, REPORT_ONLY by default | 0.01 s |
| HDR mode REPORT_AND_FIX, then REPORT_ONLY | PASS | both saved; an invalid mode is refused with 422 | 0.02 s |
| Send to HDR | PASS | `handoff.json` written, checksum valid, 18 findings, 4 open pull requests | 0.04 s |
| Clone and HDR commands | PASS (syntax) | both parse in PowerShell and their paths exist. Neither was run. See problem 2 | - |
| pytest, every test file once | PASS 433/433 | 0 failed, 0 skipped. Run as three groups of files at the same time (72 + 288 + 73), not as one command | 52 s |
| `test_health_score_feedback_and_evaluation` x 20 | PASS 20/20 | separate processes, 4 at a time | not timed |
| `npm run lint` | PASS | no messages | 16 s |
| `npm run typecheck` | PASS | no errors | 5 s |
| `npm run build` | PASS | production build | 11 s |
| Browser tests (installed Chrome, production build) | PASS 104, 4 skipped | 0 failed of 108. The skipped ones are small-screen tests that do not apply to the desktop and wide sizes | 20.1 min |
| Stop (`stop-dev.ps1`) | PASS | stopped the API and the web app; both ports free | - |
| Nothing left running | PASS | ports 8000, 3000, 8010 and 3100 free; no process of this run left | - |

Failing tests: none

## Problems found

1. **Start script and captured output (minor).** When the output of `start-dev.ps1` is piped or captured by another program, the caller waits until the app is stopped, although the app is ready. I saw this in my own wrapper. I did not test a normal PowerShell window.
2. **`claude` is not on PATH in my session.** The copied HDR command starts with `claude`, so it would not start there. `doctor.ps1` does not check for it. Your own terminal may differ; `Get-Command claude` shows it.
3. **Harmless noise.** pytest shows one deprecation warning from starlette (anyio `BlockingPortal`). npm notes that the install script of `unrs-resolver` was not approved. The browser-test server logs `ConnectionResetError: [WinError 10054]` when Chrome closes a connection; the tests around it passed.

## Not tested

- Running Claude Code or HDR, or fixing anything
- Any AI model (none is configured, so answers were built by rules)
- Approved writes to GitHub
- Setup on a computer with an empty package cache (the 56 s may have used cached packages)

## Raw logs

`setup-output.txt`, `doctor-output.txt`, `live-output.txt`, `test-out\`, and `RepoGuardian\logs\`, all in this folder.
