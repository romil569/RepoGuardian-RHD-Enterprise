# HDR: fixing what RHD found

RHD writes the health report. HDR is a separate Claude Code plugin in [`hdr-skill/`](../hdr-skill/README.md) that fixes the findings you choose, in a clone on your computer.

## Two modes

| Mode | What happens after an analysis |
| --- | --- |
| Report only (default) | Nothing. No handoff file is written |
| Report + Fix | The findings are saved to a handoff file automatically |

Choose per repository, on the overview or the Fixes page. **Send to HDR** makes the same file from a finished report, without a new analysis.

**The app cannot start HDR.** Fixing code needs Claude Code, which runs on your computer with your own account. The Fixes page shows the command. On Windows, run it in PowerShell.

Public and hosted deployments have no HDR.

## Files

They are in `hdr-work/repository-<id>/<handoff id>/`, or under `HDR_WORK_DIR`. Git and Docker ignore the folder. It holds issue text, so keep it private. Removing a repository in the app removes its files.

| File | Written by | Content |
| --- | --- | --- |
| `handoff.json` | RepoGuardian | `repoguardian-handoff/1`: repository, commit, findings, open pull requests, checksum |
| `hdr-result.json` | HDR | `repoguardian-hdr-result/1`: a decision and a status for each finding |
| `hdr-report.md` | HDR | Cause, changes, tests before and after, remaining risk, draft pull request |
| `plan.json`, `state.json`, `guard.json` | HDR | The plan, progress and your approvals |
| `unfinished-*.patch` | HDR | Changes from a fix that was stopped |

A handoff with the wrong checksum or another format version is refused with an explanation. The text of possible security reports is left out, and text shaped like a credential is removed.

RepoGuardian shows "Fixed" only when the result has a commit and a test that failed before and passes after. A docs change needs a commit and its diff.

RHD never waits for HDR. The handoff is made after the report is saved. If it fails, the report stays complete and the audit log says what happened.

## What protects you

- Only a message made up of `HDR APPROVE <IDs>` or `HDR RUN TESTS` lines approves anything. Other text cannot, wherever it comes from.
- A Claude Code hook refuses edits, branches, commits, network tools and other programs until then. It also refuses pushes at all times. If the hook does not run, HDR's scripts stop.
- HDR's script, not the model, runs the tests, compares the results and makes the commit.

## Limits

- The hook is not a sandbox. After you allow tests, the repository's test code runs with your user's rights. Keep Claude Code's permission prompts on, and allow tests only for repositories you trust.
- RHD's findings come from fixed rules and can be wrong. HDR checks each one in the code, and it can be wrong as well. Read the diff before you publish a fix.
- RHD does not read the changed files of every open pull request, so HDR can miss that a fix already exists. The plan says when this applies.
- The automatic file check covers Python syntax, relative Python imports, JSON, and links between documents. Claude looks for other problems while reading.
