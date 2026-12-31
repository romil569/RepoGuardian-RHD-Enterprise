# Progress

Read this first to resume the work. It holds no secrets. Last update: 31 December 2026.

## Now

**All gates are finished.** The work is in one pull request, which only the owner merges. Four local models were compared on the same 10 bugs: Fast uses `qwen3.5:4b` (6 of 10), Careful `qwen3.5:9b` (7 of 10), and no wrong fix passed. See [hdr.md](hdr.md).

The owner approved going from gate to gate without stopping, as long as the checks of a gate pass. One branch and one pull request are approved. Still not allowed: merging, pushing to `main`, publishing, posting, spending money, creating accounts, deleting the owner's files, and running code from other people's repositories.

| Measured on the laptop, `pallets/click` | Before | Now |
| --- | --- | --- |
| First analysis | 102 s | 17 s, open issues after 6 s |
| Refresh | 75 s | 4 s |
| Start without `-Setup` | - | 4 s |

## Done

| Gate | Result | Where to look |
| --- | --- | --- |
| 1 Plan | Approved, with the list of files to change, add or delete | Plan document |
| 2 Design | "Reactor" chosen: vertical beam and 5 rings, wide enough for code | commits `f67398f`, `781b227` |
| 3 HDR test | `qwen3.5:9b` through Ollama fixed 6 of 10 bugs, so fixing is not marked as experimental | commits `6eb15fb`, `99b511e`, `f702919` |
| 4 RHD | "Fact" statements: 200 of 217 correct (92%) in three rounds with 15 repositories. The target of 95% was missed, so the two weak kinds are now "possible" | [evaluation.md](evaluation.md) |
| 5 HDR and Deck | Connect HDR with three real checks, plan, approve, stop, undo, put back, one yes per commit, fix report, Command Deck with real data | [hdr.md](hdr.md), `frontend/tests/e2e/deck.spec.ts` |
| 6 Release check | Tests, lint, types and builds pass. Hostile input, foreign host names, wrong origins and damaged files are refused. Speed measured on the laptop | [RELEASE_READINESS.md](RELEASE_READINESS.md) |
| 7 Audit | Every feature used in Chrome on the laptop: 74 RHD features, 24 HDR steps, 306 presses on 15 pages. Found: scrolling led to an empty page, Ctrl+K was lost right after Escape, the weekly chart made the page jump on phones, two tabs that opened the same page at once could cause a server error, and HDR called a finding fixable for a reason that the code contradicts | `frontend/tests/e2e/`, `backend/tests/test_hdr_fast.py` |
| 8 Fixes | All of them are fixed, each with a test that failed before | commits `50e1236`, `a1aea34` and the later ones |
| 8b Second pass on the laptop | 74 of 74 RHD features and 23 of 23 HDR steps passed. On the way it found that HDR froze on a long name, that the Fixes page could offer the command of an older report, that the Deck could call a clone clean when it was not, and that the tests deleted real HDR files. All fixed, each with a test | commits `08d82fe`, `8daeba3`, `bf89a25` |
| 9 Handover | README, license, privacy page, website page (not published), screenshots, video and GIF | [README](../README.md), `docs/media/` |

## Next step

The owner reads the pull request and decides about merging. [RELEASE_READINESS.md](RELEASE_READINESS.md) says what to do before the public demo is updated.

## Open problems

- "Possible" statements are judgments and are often wrong: 135 of 186 were right (72.6%). The kinds that were wrong most often were removed after that.
- The accuracy numbers come from one AI reader, not from a person.

## Not tested yet

- Approved writes to GitHub, private repositories, Firefox (not installed).
- HDR through the real Claude Code in the finished app.

## Needed from the owner

- Nothing to go on. The final report lists the steps that only the owner can do.

## Where the code is

- Branch `enterprise-command-deck`, made from `main` of the GitHub repository. The laptop project has the same commits.
