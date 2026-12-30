# HDR: fixing what RHD found

RHD writes the health report. HDR is a separate Claude Code plugin in [`hdr-skill/`](../hdr-skill/README.md) that fixes the findings you choose, in a clone on your computer.

## Set up once

HDR is optional. RepoGuardian works without it.

1. You need a paid Claude plan (Pro, Max, Ultra, Team or Enterprise) or a Claude Console account. The free plan does not include Claude Code.
2. Install Git and Python 3.9 or newer. On Windows, install [Git for Windows](https://git-scm.com/downloads/win), because HDR's guard runs in its shell.
3. Install Claude Code for the terminal. The Claude desktop app alone is not enough.

   | System | Command |
   | --- | --- |
   | Windows PowerShell | `irm https://claude.ai/install.ps1 \| iex` |
   | macOS, Linux, WSL | `curl -fsSL https://claude.ai/install.sh \| bash` |

4. Open a new terminal and run `claude --version`. If the command is not found, see [Claude Code's setup page](https://code.claude.com/docs/en/setup).
5. Run `claude` once and sign in through the browser.

## Fix something

1. In RepoGuardian, open **Fixes** and press **Send to HDR**.
2. Clone the repository with the command that the page shows, and install what its tests need. HDR installs nothing.
3. In the clone, run the HDR command from the page. HDR sorts the findings, shows a plan and stops.
4. To approve, send only the lines it gives you, such as `HDR APPROVE ISSUE-10` and `HDR RUN TESTS`.
5. HDR shows the diff of each fix and waits. Send `HDR COMMIT ISSUE-10` to commit it on its local branch, or ask HDR to stop that finding.
6. Read `hdr-report.md` and the local branch. HDR never pushes. Publishing is up to you.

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

- Only a message made up of `HDR APPROVE <IDs>`, `HDR RUN TESTS` or `HDR COMMIT <ID>` lines approves anything. Other text cannot, wherever it comes from.
- A Claude Code hook refuses edits, branches, commits, network tools and other programs until then. It also refuses pushes at all times. If the hook does not run, HDR's scripts stop.
- HDR's script, not the model, runs the tests, compares the results and makes the commit.
- Every commit needs its own yes. The yes is tied to the exact change that was shown: if a file or the message changes afterwards, HDR refuses to commit.

## Limits

- The hook is not a sandbox. After you allow tests, the repository's test code runs with your user's rights. Keep Claude Code's permission prompts on, and allow tests only for repositories you trust.
- RHD's findings come from fixed rules and can be wrong. HDR checks each one in the code, and it can be wrong as well. Read the diff before you publish a fix.
- RHD does not read the changed files of every open pull request, so HDR can miss that a fix already exists. The plan says when this applies.
- The automatic file check covers Python syntax, relative Python imports, JSON, and links between documents. Claude looks for other problems while reading.
