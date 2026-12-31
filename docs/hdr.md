# HDR: fixing what RHD found

RHD writes the health report. HDR fixes the findings you choose, in a copy of the repository on your own computer. It is free and optional: RepoGuardian works fully without it.

HDR shows a plan first. It asks you before it changes code, before it runs the project's tests, and before each commit. It never pushes.

## Set up once

1. Install Git, if you do not have it.
2. Install [Ollama](https://ollama.com/download), a free program that runs AI models on your computer, and start it.
3. Open **Fixes** in RepoGuardian. It reads your computer's memory and suggests a model. Copy the command it shows and run it in a terminal.

| How HDR works | Suggested model | Download | License | Needs |
| --- | --- | --- | --- | --- |
| **Fast** (default) | `qwen3.5:4b` | 3.4 GB | Apache 2.0 | Graphics card with 5 GB, or 15 GB of memory |
| **Careful**, for hard bugs | `qwen3.5:9b` | 6.6 GB | Apache 2.0 | Graphics card with 7 GB, or 15 GB of memory |

With less memory, HDR makes plans and writes no fixes. You can pick any model that Ollama has on your computer.

Fast looks only at the related functions, asks the model few and short questions, and has two tries. If it fails, the page offers Careful. HDR never switches by itself. Careful looks at more code, works in smaller steps and has three tries. Both write a failing test first, run all tests afterwards and ask you before each commit.

### What we measured

On 31 December 2026, each model got the same 10 small bugs in a test repository made for this purpose. The laptop has an RTX 5050 with 8 GB and 24 GB of memory. "Wrong" means that a fix passed all tests of the project but failed a hidden one.

| Model | Mode | On the graphics card | Load | First word | Words per second | Plan for 10 | Time per bug | Fixed | Wrong |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `qwen3.5:4b` | Fast | 3.4 GB, 100% | 14.9 s | 0.7 s | 47 | 24 s | 24 s | 6 of 10 | 0 |
| `qwen3.5:9b` | Fast | 6.4 GB, 87% | 23.7 s | 1.1 s | 22 | 49 s | 54 s | 6 of 10 | 0 |
| `bonsai-2:9b` | Fast | 3.1 GB, 100% | 9.1 s | 1.0 s | 72 | 29 s | 19 s | 5 of 10 | 0 |
| `nemotron-3.5-bolt:e2b` | Fast | 1.8 GB, 100% | 10.7 s | 0.2 s | 90 | 9 s | 18 s | 2 of 10 | 0 |
| `qwen3.5:4b` | Careful | not measured | 5.9 s | 0.4 s | 62 | 157 s | 43 s | 5 of 10 | 0 |
| `qwen3.5:9b` | Careful | 6.7 GB, 83% | 19.7 s | 0.6 s | 25 | 258 s | 52 s | 7 of 10 | 0 |

The first two rows ran on battery and the others on the charger, where the card is faster. Each row is one run, so a difference of one bug can be chance. "0 wrong" in 10 bugs does not mean that it cannot happen: in earlier practice rounds with other bugs, `qwen3.5:9b` twice made a wrong fix that passed. That is why you read every change before the commit.

The engine was improved after that table. The two suggested pairs then ran again, on the same 10 bugs and on 10 new ones that were written after the engine was finished and run only once:

| Model and mode | The 10 known bugs | 10 new bugs | Together | Wrong | Plan for 10 | Time per bug | Slowest |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `qwen3.5:4b`, Fast | 5 | 8 | 13 of 20 | 0 | 19 to 25 s | 24 to 25 s | 49 s |
| `qwen3.5:9b`, Careful | 9 | 7 | 16 of 20 | 0 | 217 to 262 s | 56 to 82 s | 198 s |

In the final check in Chrome on 31 December, HDR fixed a broken import that was planted in the test copy: plan 7 seconds, fix 8 seconds. It could not fix issue 1 of the test repository, "login fails", in two tries. The report gives no example address, and that may be the reason. The plan also called two findings fixable that were not: one was about code that does not exist, and one said that a function is missing although it is there. HDR now refuses the second kind. The causes in a plan are possible, not certain, and the Deck says so.

One round before that, Careful let one wrong fix through. The second look that it now takes, and the rule that a test must use the example from the report, were added because of it. A model that fails usually fails safely: it writes no usable test, or its fix does not pass, and nothing is committed.

## Fix something

1. On **Fixes**, choose the model and the folder with your copy of the repository. No copy yet? **Get a copy for HDR** downloads one from GitHub. HDR installs nothing else, so install what the project's tests need yourself. HDR uses the project's own `.venv` if there is one.
2. Press **Connect HDR**. RepoGuardian checks three things: Ollama is running, the folder is a clean copy of this repository, and the model answers. Only then does the Command Deck open. If a check fails, the normal page stays and says why.
3. HDR reads the most important findings and sorts them: can be fixed, needs information, duplicate, already in a pull request, needs your decision, or not in this code. **Read more findings** continues with the rest.
4. Tick what HDR may fix, allow it to run the project's tests, and press **Approve**.
5. For each finding, HDR makes a local branch, writes a test that fails because of the bug, makes the smallest fix and runs all tests. Then it shows the change and waits. Press **Approve commit** or **Reject**. A change that only touches a document needs no test.
6. At the end, read the fix report. It holds the proof, the remaining risk and the text of a draft pull request. Publishing is up to you.

| Button | What it does |
| --- | --- |
| Stop | Ends the current work. The copy goes back to how it was, and an unfinished change is kept as a patch file |
| Undo | Removes the branch of the last fix. The change is kept, and **Put this fix back** restores it |
| Normal view | Shows the normal pages. HDR stays connected |
| Disconnect | Ends the session. Finished commits stay |

HDR gives up on a finding after 2 failed tries in Fast, 3 in Careful, or 20 minutes, and says what it tried. **Plan only** never changes a file.

## Two modes

| Mode | What happens after an analysis |
| --- | --- |
| Report only (default) | Nothing. No handoff file is written |
| Report + Fix | The findings are saved to a handoff file automatically |

Choose per repository, on the overview or the Fixes page. **Send to HDR** makes the same file from a finished report, without a new analysis. Neither mode starts HDR. Only **Connect HDR** does.

Public and hosted deployments have no HDR.

## Use Claude Code instead

The same HDR also runs as a Claude Code plugin, in [`hdr-skill/`](../hdr-skill/README.md). It needs a paid Claude plan or a Claude Console account. RepoGuardian cannot start it for you.

1. Install Claude Code for the terminal. The desktop app alone is not enough. On Windows, also install [Git for Windows](https://git-scm.com/downloads/win) and Python 3.9 or newer.

   | System | Command |
   | --- | --- |
   | Windows PowerShell | `irm https://claude.ai/install.ps1 \| iex` |
   | macOS, Linux, WSL | `curl -fsSL https://claude.ai/install.sh \| bash` |

2. Run `claude` once and sign in through the browser. If the command is not found, see [Claude Code's setup page](https://code.claude.com/docs/en/setup).
3. On **Fixes**, press **Send to HDR**, then open **Use Claude Code instead**. Run the command from the page in your clone.
4. HDR shows a plan and stops. To approve, send only the lines it gives you, such as `HDR APPROVE ISSUE-10`, `HDR RUN TESTS`, `HDR COMMIT ISSUE-10` or `HDR UNDO ISSUE-10`.

This way was not tried with a real Claude Code session in the finished app.

## Files

They are in `hdr-work/repository-<id>/<handoff id>/`, or under `HDR_WORK_DIR`. Git and Docker ignore the folder. It holds issue text, so keep it private. Removing a repository in the app removes its files. Copies made with **Get a copy for HDR** are in `hdr-work/clones/`.

| File | Written by | Content |
| --- | --- | --- |
| `handoff.json` | RepoGuardian | `repoguardian-handoff/1`: repository, commit, findings, open pull requests, checksum |
| `hdr-result.json` | HDR | `repoguardian-hdr-result/1`: a decision and a status for each finding |
| `hdr-report.md` | HDR | Cause, changes, tests before and after, remaining risk, draft pull request |
| `plan.json`, `state.json`, `guard.json` | HDR | The plan, progress and your approvals |
| `unfinished-*.patch`, `undone-*.patch` | HDR | Changes from a fix that was stopped or undone |

A handoff with the wrong checksum or another format version is refused with an explanation. The text of possible security reports is left out, and text shaped like a credential is removed.

RepoGuardian shows a fix as committed only when the result has a commit and a test that failed before and passes after. A docs change needs a commit and its diff.

RHD never waits for HDR. The handoff is made after the report is saved. If it fails, the report stays complete and the audit log says what happened.

## What protects you

- The model cannot run commands. It can only read, search and edit inside the chosen folder. RepoGuardian's own code creates the branch, runs the test command you allowed and makes the commit.
- Text from issues and code is treated as data. It is shown as plain text, and instructions hidden in it cannot approve anything.
- Every commit needs its own yes. The yes is tied to the exact change that was shown: if a file or the message changes afterwards, HDR refuses to commit.
- A fix that changes or removes existing tests is refused. So is one that takes a check away or makes a function always give the same answer.
- A document is changed only when the new text gives a value, a name or a path that is in the code, or corrects spelling. No test can check a text, so compare it yourself before you approve.
- In Fast, the model checks the test and the change once more. If it doubts a change and still keeps it, you see the doubt next to the diff.
- RepoGuardian talks to Ollama at `127.0.0.1` only. Models that Ollama runs in the cloud are not offered.
- With Claude Code, only a message made up of `HDR …` lines approves anything. A hook refuses edits, commits, network tools and other programs until then, and pushes always. If the hook does not run, HDR stops.

## Limits

- With a local model, HDR proves and fixes code only in **Python projects that already have pytest tests**. In other projects it still sorts the findings, writes plans and corrects documents.
- There is no sandbox. After you allow tests, the repository's test code runs with your user's rights. So does the code that the model just wrote. A filter refuses code from the model that starts programs, uses the network or deletes files, but a filter can miss things. Allow tests only for repositories you trust. With Claude Code, keep its permission prompts on.
- RHD's findings come from fixed rules and can be wrong. HDR checks each one in the code, and it can be wrong as well. Read the diff before you publish a fix.
- RHD does not read the changed files of every open pull request, so HDR can miss that a fix already exists. The plan says when this applies.
- The automatic file check covers Python syntax, relative Python imports, JSON, and links between documents. The model looks for other problems while reading.
