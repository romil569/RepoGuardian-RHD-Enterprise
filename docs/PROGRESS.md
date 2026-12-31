# Progress

Read this first to resume the work. It holds no secrets. Last update: 31 December 2026.

## Now

**Gate 4 (RHD, normal look, accuracy numbers): in progress.** Never pass a gate without the owner's yes.

## Done

| Gate | Result | Where to look |
| --- | --- | --- |
| 1 Plan | Approved, with the list of files to change, add or delete | Plan document |
| 2 Design | "Reactor" chosen: vertical beam and 5 rings, wide enough for code. Prototype with sample data | commits `f67398f`, `781b227` |
| 3 HDR test | `qwen3.5:9b` through Ollama fixed 6 of 10 bugs. HDR asks before every commit and never pushes | commits `6eb15fb`, `99b511e`, `f702919`, [hdr.md](hdr.md) |
| 4 RHD | Labelled statements with evidence, side panel, saved report history, export, import, clear error messages | commits `8bee8bb` to `7cb0809`, [evaluation.md](evaluation.md) |

## Next step

See "Now". Then Gate 5: finished HDR, the connection and the Command Deck. Then Gate 6: release check.

## Open problems

- "Possible" statements are judgments and are often wrong. See [evaluation.md](evaluation.md).

## Not tested yet

- Approved writes to GitHub, private repositories, Firefox, a clean Windows PC with only the README.
- HDR through the real Claude Code in the finished app.

## Needed from the owner

- Yes or no at the end of each gate.

## Where the code is

- Branch `command-deck`. The state before Gate 2 is on `before-gate2`. Everything is local, nothing was pushed.
- The folder on the Windows laptop still holds the version from before this work and has no git.
