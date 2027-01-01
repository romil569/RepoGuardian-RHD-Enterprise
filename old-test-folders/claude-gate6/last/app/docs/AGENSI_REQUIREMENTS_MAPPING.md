# Agensi requirements mapping

Checked on 30 December 2026. This covers the standalone skill in `agensi-skill/` and its package, `dist/repoguardian-agensi-skill.zip`. It does not cover the RepoGuardian application.

**Status: ready for manual upload. Not submitted, and not reviewed by Agensi.**

## Sources

- What Joeri at Agensi asked for, as recorded in the project brief.
- Agensi documentation: [Package your skill](https://www.agensi.io/docs/packaging), [Submit on the website](https://www.agensi.io/docs/submit-on-the-website), [Review and approval](https://www.agensi.io/docs/review-and-approval), [What you can sell](https://www.agensi.io/docs/what-you-can-sell), [Security](https://www.agensi.io/security).
- The [Agent Skills specification](https://agentskills.io/specification).
- Skill documentation for [Claude Code](https://code.claude.com/docs/en/skills) and [Codex](https://developers.openai.com/codex/skills). The [Cursor documentation address](https://cursor.com/docs/skills) redirected to a page for Grok Build that lists the Cursor folders, so confirm the Cursor install path in your own version.

Agensi's pages were read through a tool that summarizes them. Follow the live form where it differs.

## Requirements

| Requirement | Source | How it is met | Checked by |
| --- | --- | --- | --- |
| `SKILL.md` at the ZIP root | Joeri | It is the first entry in the archive | `build_zip.py` |
| Name and description at the start | Joeri, specification | YAML frontmatter, using only standard fields | `build_zip.py`, `agentskills validate` |
| ZIP of 50 MB or less, 1,000 files or fewer | Joeri, Agensi docs | About 60 KB, 18 files | `build_zip.py` |
| Scripts and references where needed | Joeri | 4 scripts, 4 references | Package contents |
| One specific job | Joeri | One repository in, one health report out | `SKILL.md` |
| Practical worked examples | Joeri | 5 examples and one full sample run | `examples/` |
| Clear marketplace description | Joeri | `agensi-skill/packaging/LISTING.md` | Field limits checked |
| Free listing | Joeri, romil's decision | Choose Free in the form. No payout setup is needed | You, on upload |
| No bundled dependencies or binaries | Agensi docs | Python standard library only, every file is text | `build_zip.py` |
| No secrets | Agensi docs, brief | Pattern scan of every packaged file | `build_zip.py` |
| No hidden behaviour, encoded code or shell execution | Agensi docs | Plain source. The one subprocess call runs `gh` with a fixed argument list | `build_zip.py`, tests |
| No reading of environment variables combined with network calls | Agensi docs | No script reads environment variables | Tests |
| Network use is disclosed | Agensi docs | `api.github.com` only, stated in `SKILL.md`, the README and the listing | Tests |
| Each script runs alone | Agensi docs | No script imports another. Data passes through files the user can see | Tests |
| Does not depend on your own server or app | Agensi docs | Works without the RepoGuardian application | Smoke test after unpacking |
| No links to other sites in the listing | Agensi docs | Listing text has none | Read by hand |

## Differences found between sources

- **ZIP layout.** Joeri asked for `SKILL.md` at the root. One Agensi article asks for a single top folder. Their packaging page says a `SKILL.md` at any depth is found. The package follows Joeri, which fits the packaging page too.
- **Review time.** Joeri said usually 24 hours. The documentation says up to 48.
- **Name.** The specification requires a lowercase name with hyphens, so `SKILL.md` uses `repoguardian-github-health`. The listing form wants a readable title, so use the one in `LISTING.md`.
- **Script size.** Agensi suggests keeping each script's logic under 20 KB. `analyze.py` is 34 KB and `collect.py` 30 KB, comments and patterns included. Splitting them would mean repeating shared code, because each script must run alone, so they were kept whole. This is a guideline, but a reviewer may mention it.

## What was tested

Everything here was run on 30 December 2026.

| Check | Result |
| --- | --- |
| Automated tests of this version, Linux, Python 3.13 and 3.9 | 69 passed on each |
| `agentskills validate` (skills-ref 0.1.1) on the unpacked ZIP | Valid |
| Build, unpack into a folder with a space, and run the sample | Passed |
| Windows 11, PowerShell 5.1, Python 3.12: unpack, test, build | Passed with an earlier build (49 tests), and the ZIP was byte-identical to the Linux one |
| Full investigation by a fresh agent that followed only the packaged instructions | Completed. It exposed 10 weaknesses, all fixed |
| Second full investigation, on psf/requests | Report passed validation. Of 18 claims checked by the same agent, 17 held and 1 was incomplete |
| Collected values compared with GitHub by a separate script | Last runs on six large repositories: 6,333 values, 0 mismatches |
| Private repository, signed in with the GitHub CLI | Works, and the report carries a private warning. Without a sign-in it stops with a clear message |
| Claude Code 2.1.358 finds the installed skill | Yes, it is listed |

### How often the rules are right

The rules were tuned on psf/requests and pandas. They were then frozen and judged by reading the issues and pull requests of repositories they had not seen. The reader was an AI agent, not a second person.

| Result, right / debatable / wrong | click and celery | black and scrapy, after more fixes |
| --- | --- | --- |
| Reasons given for pull request risk | 36 / 2 / 2 | 48 / 0 / 0 |
| Release signals | 5 / 2 / 7 | 1 / 0 / 1 |
| Missing details | 5 / 7 / 4 | 1 / 3 / 3 |
| Security signals | 1 / 0 / 0 | none shown, and at least 2 real ones missed |
| Automatic duplicate pairs | 0 / 1 / 9 | removed from the report |

What this means:

- Collected facts and pull request reasons are dependable.
- Issue signals are hints. The skill tells the agent to check each one, delete wrong rows and say how many it removed.
- Duplicates are now found by the agent reading titles and bodies. In black it listed five likely pairs, and word matching had found only one of them. Nobody else has confirmed those five.
- The mistakes from the last run led to five more small fixes, each with a test. The rates were not measured again after that, and that last build was not rerun on Windows.

### Not tested

- Claude Code starting the skill by itself from a plain request. It is installed and listed, but the command-line copies available for testing are not signed in.
- Codex, Cursor and macOS.
- The removal of issue-form text from long reports, on a real repository that needs it. Automated tests cover it.
- Agensi's own scanner and review.

## Why the rules differ from the application's

The skill keeps RHD's approach of fixed rules, linked evidence and cautious release wording. Several rules were rebuilt, because the application's versions fit its demo data:

- `advanced_intelligence.py` adds fixed bonuses to the duplicate score for the words "auth", "upload" and "image". The skill uses general word weighting with no topic bonuses.
- Its health score subtracts 4 points per open issue, so 25 open issues give a backlog score of 0 at any project size. The skill reports separate indicators and no total.
- `pr_intelligence.py` scores PR risk from words in the title and description. The skill uses the files that changed.
- Its response score is 100 when there is no response data. The skill reports "unknown".

The skill's thresholds are also judgement, not measured accuracy.

## How to submit

Steps 1 and 2 are optional. They cover the first gap above and take a few minutes.

1. Unzip `dist/repoguardian-agensi-skill.zip` into a new folder named `C:\Users\YOU\.claude\skills\repoguardian-github-health`. `SKILL.md` must be directly inside that folder.
2. Start Claude Code in any project and ask: "Check the health of romil569/RepoGuardian-Demo". Confirm that it writes `repoguardian-report\report.md` and that validation ends with `PASSED`.
3. Go to agensi.io/sell and sign up with Google.
4. Open Dashboard, then Settings, and turn on Creator Mode. Add your creator name and a short bio.
5. Open agensi.io/dashboard/submit.
6. Upload `repoguardian-agensi-skill.zip` exactly as it is. Do not unzip and re-zip it.
7. Fill in each field from `agensi-skill/packaging/LISTING.md`. The form can fill empty fields for you, so check anything it writes.
8. Check the detected permissions. They should show terminal commands, file writing and `api.github.com`, and nothing else.
9. Set the price to Free. Skip the payout setup.
10. Check the preview, then submit.
11. Watch your email and the dashboard. If it is rejected, read the named check, fix it, rebuild the ZIP, open the listing and choose Resubmit. The same file cannot be uploaded again unchanged.

If you later change Free to paid, people who used it for free must buy it to keep using it.

## Rebuild after a change

```powershell
python -m unittest discover -s agensi-skill/packaging/tests
python agensi-skill/packaging/build_zip.py
```

Increase `version` in `SKILL.md` for each update you upload.
