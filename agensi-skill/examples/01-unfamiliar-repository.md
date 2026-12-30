# Example 1: an unfamiliar repository

> **Real run.** The scripts were run on the public repository `romil569/RepoGuardian-Demo` on 30 December 2026. That repository exists for testing, and its README says its issues and releases are fictional. The findings below describe what was really there on that date.

## Request

"I've just been added to romil569/RepoGuardian-Demo. What is it, and what should I look at first?"

## Commands

```bash
python3 "SKILL_DIR/scripts/collect.py" romil569/RepoGuardian-Demo --pr 15 --pr 16 --issue 8 --out repoguardian-report
python3 "SKILL_DIR/scripts/analyze.py" repoguardian-report/evidence.json
python3 "SKILL_DIR/scripts/report.py" repoguardian-report/findings.json
```

## Script output

```text
Wrote repoguardian-report/findings.json: 3 P1, 0 P2, 11 P3 issues; 1 pairs with similar wording to read; 0 high-risk PRs
Wrote repoguardian-report/report.md with 4 passages left for the agent to write.
```

## What the agent adds

The draft gives counts, tables and links. It cannot say what the project is. After reading the README, the file list and the patches, the agent writes:

> **Interpretation, from file names and the collected patches.** There are two independent parts. `src/repoguardian_demo/auth.py` validates logins, and `src/repoguardian_demo/uploads.py` decides whether an image may be uploaded. Each has one test file. No collected evidence shows the two parts calling each other, and the tree has no web server or user interface, although several issues mention forms and screens.

The last sentence is the useful part for a newcomer. The issues describe an application that the repository does not contain.

## Check

```text
PASSED: 0 errors, 0 warnings
```

The full report is [sample-run/report.md](sample-run/report.md), and its input is [sample-run/evidence.json](sample-run/evidence.json). Contributor account names in that file were replaced.
