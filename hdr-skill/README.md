# HDR

A Claude Code plugin that takes the findings of a RepoGuardian report and fixes the ones you choose, in a local clone. It never pushes.

## Use

1. In RepoGuardian, press **Send to HDR**, or choose **Report + Fix** before an analysis.
2. Copy the command from the **Fixes** page and run it in a terminal inside your clone:

   ```
   claude "/hdr:fix <path to handoff.json>" --plugin-dir "<RepoGuardian>/hdr-skill" --add-dir "<handoff folder>"
   ```

3. HDR checks the clone, sorts every finding and shows a plan. It stops there.
4. Send only these lines, with the IDs you want:

   ```
   HDR APPROVE ISSUE-10 HDR-1
   HDR RUN TESTS
   ```

   The second line lets the repository's own tests run on your computer. A code fix needs it. A docs fix does not.
5. After each fix, HDR shows the diff and the test result, and waits. Nothing is committed until you send `HDR COMMIT ISSUE-10` for that fix.
6. Each fix gets its own local branch, such as `hdr/issue-10`. `hdr-report.md` in the handoff folder has the proof and a draft pull request text.

`--plugin-dir` is needed. It also loads the safety guard, and HDR stops without it.

## Needs

[Claude Code for the terminal](https://code.claude.com/docs/en/setup), signed in once with a paid plan or a Console account (the Claude desktop app alone is not enough), Git and Python 3.9 or newer. On Windows, Git for Windows, because the guard runs in its shell. HDR installs nothing.

## Parts

| Path | Content |
| --- | --- |
| `skills/fix/SKILL.md` | What Claude does |
| `scripts/hdr.py` | Checks, plan, tests, commits and report |
| `scripts/guard.py`, `hooks/hooks.json` | The guard that refuses everything not approved |
| `tests/` | `python -m pytest hdr-skill/tests` |

File formats, protection and limits: [docs/hdr.md](../docs/hdr.md).
