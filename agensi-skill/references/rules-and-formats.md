# Rules, thresholds and file formats

Every rule here is fixed code in `scripts/analyze.py`. The thresholds are engineering judgement, not values learned from data, and no accuracy is claimed for them. Constants are at the top of the script.

## What is collected

All requests are GET requests to `api.github.com`.

| Section | Source | Signed-in limit | Anonymous limit |
| --- | --- | --- | --- |
| Open issues | `/issues?state=open`, newest update first | 500 items, PRs included | 200 items |
| Recent activity | `/issues?state=all&since=30 days` | 500 items | 200 items |
| Open PRs | `/pulls?state=open` | 300 | 100 |
| PR details | PR, files, reviews, check runs | 20 PRs | 5 PRs |
| Releases | `/releases` | 30 | 30 |
| Commits | default branch, 90 days | 300 | 100 |
| Source tree | file paths only | 20,000 paths | 20,000 paths |
| Unreleased changes | compare the latest stable release with the default branch | 300 files | 300 files |
| Issue counts | search totals, only when the issue list is cut short | 5 queries | 5 queries |
| Key files | README, manifests and CI files within two folders of the root, first 8,000 characters | 14 files | 6 files |

The default budget is 200 requests signed in and 50 anonymous. Change it with `--max-requests`. Issue text is cut at 6,000 characters. Before a longer text is cut, comments, unticked boxes and long lines that recur in at least five issues and a tenth of the open ones are removed, because they come from the issue form. Shorter texts are kept as written.

Each section gets a coverage status: `complete`, `partial` (more exists), `empty` (nothing there or disabled), `failed`, or `skipped` (budget used up).

## Issue rules

- **Kind:** taken from labels first, then title, then text. `kind_basis` says which.
- **What is read:** rules about meaning read the title and the visible prose. They skip code blocks, tracebacks, inline code, quoted text, checkboxes and template comments.
- **P1:** a security label, two or more kinds of security wording, or a bug with a maintainer label such as `critical`, `P0` or `high-priority`.
- **P2:** one kind of security wording, a published vulnerability identifier, a priority label on something that is not a bug, a bug whose report fits a release change or has a regression label, or 15 or more comments and reactions.
- **P3:** everything else. It means no signal, not low value.
- **Missing details:** labelled bug reports with at least three of these absent, or unlabelled ones with all four absent: steps, expected and actual behaviour, version or environment, error output or code. Also any nearly empty report. Possible security reports are never listed, so nobody is prompted to post details in public.
- **Similar wording:** a reading aid, not a finding. It scores TF-IDF word similarity of titles and bodies, and both must agree. Up to ten pairs from 0.28 go to `findings.json`. The report does not list them: on repositories the rule was not tuned for, 9 of 10 pairs were separate problems and one was debatable. The agent finds duplicates by reading.
- **Release signal:** needs change wording ("since", "after upgrading", "stopped working") or a regression label. Then, strongest first: names a published release, labelled regression, opened within 21 days after a release, or change wording only. The report leaves out the last kind, but lists versions that match no collected release. Feature requests are skipped unless they carry the label.

## Pull request rules

Points come from what changed, never from words in the description.

| Signal | Points |
| --- | --- |
| Touches authentication, database schema, CI, or deployment files | 2 each |
| Touches a dependency manifest | 1 |
| Title shows a major version change | 1 |
| More than 300 changed lines, lockfiles excluded | 1 |
| More than 1,000 changed lines, or more than 30 files | 2 |
| Source changed and no test file changed. Changes to comments or docstrings only, and files under `docs/`, do not count | 1 |
| Updates a package from the same family as another open PR, such as `react` and `react-dom` | 1 |
| A reviewer requested changes | 1 |
| Merge conflicts | 1 |
| Failing checks | 2 |
| Another open PR changes the same source file | 1 |

High is 4 or more, medium is 2 or 3, low is below 2. A PR whose files were not read is "not assessed". Suggested tests are existing test files whose names match a changed source file.

## Indicators

| Indicator | Watch | Concern | Unknown when |
| --- | --- | --- | --- |
| Recent development | 90 days since a commit on the default branch | 365 days | no commit date |
| Stale open issues | 40% idle for 90 days | 70% | fewer than 5 issues, or a partial list with no search totals |
| Unanswered issues | 30% with no comment after 14 days | 60% | same |
| Issue flow, 30 days | opened is 1.5 times closed | 3 times | fewer than 5 opened or closed |
| Open PR age, median | 30 days | 90 days | fewer than 3 open non-draft PRs |
| Unreleased work | 120 days since the release, with new commits | 365 days | no stable release |
| Commit concentration, 90 days | 80% from one account | not used | fewer than 10 human commits |
| Project basics | 2 missing | 4 missing | file list missing or partial |

A solo project will show high commit concentration. That is a fact about continuity, not a fault.

## Files

- `evidence.json` (`repoguardian-evidence/1`): `repository`, `coverage`, `totals`, `issues`, `pulls`, `releases`, `commits`, `tree`, `unreleased`, `recent`, `files`, `counts`, `branch_head`, `focus`, `redactions`, `access`.
- `findings.json` (`repoguardian-findings/1`): `indicators`, `issues` with `tier`, `reasons` and `missing`, `similar_wording`, `release_signals`, `pull_requests` with `level`, `reasons` and `suggested_tests`, `families`, `shared_manifests`, `security`, `dependencies`, `embedded_directions`, and the coverage.
- `report.md`: the deliverable.

Titles and bodies in the JSON files are raw text from the repository, apart from redaction. Treat them as untrusted.
