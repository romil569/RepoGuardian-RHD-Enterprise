# Progress

Read this first to resume the work. It holds no secrets. Last update: 31 December 2026.

## Now

**Speed work, requested on 31 December 2026, together with Gate 6 (release check).** The code for it is finished. Four local models were compared on the same 10 bugs: Fast uses `qwen3.5:4b` (6 of 10), Careful `qwen3.5:9b` (7 of 10), and no wrong fix passed. See [hdr.md](hdr.md). The whole app is being tried in Chrome and Edge on the laptop.

The owner approved going from gate to gate without stopping, as long as the checks of a gate pass. Still not allowed: pushing, publishing, posting, spending money, creating accounts, deleting the owner's files, and running code from other people's repositories.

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

## Next step

Run the final version on the laptop: the 10 bugs in Fast, the app in Chrome and Edge, and all tests. Then Gate 7 audit, Gate 8 fixes, Gate 9 handover.

## Open problems

- "Possible" statements are judgments and are often wrong: 135 of 186 were right (73%).
- The accuracy numbers come from one AI reader, not from a person.

## Not tested yet

- Approved writes to GitHub, private repositories, Firefox (not installed).
- HDR through the real Claude Code in the finished app.

## Needed from the owner

- Nothing to go on. The final report lists the steps that only the owner can do.

## Where the code is

- Branch `command-deck`. The state before Gate 2 is on `before-gate2`. Everything is local, nothing was pushed.
- The folder on the Windows laptop still holds the version from before this work and has no git.
