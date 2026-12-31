# Example 5: a repository with insufficient evidence

> **Illustrative data.** `example-org/sample-app` is invented for this example. The tables are real script output for that invented input: three files, one recent commit, issues turned off, no releases.

## Request

"Give me a health report for this repo."

## What the rules found

| Indicator | State | Measured |
| --- | --- | --- |
| Recent development | **ok** | last commit on main 1 days ago |
| Stale open issues | **unknown** | needs a complete list of at least 5 open issues; 0 collected, list is empty |
| Unanswered issues | **unknown** | needs a complete list of at least 5 open issues; 0 collected, list is empty |
| Issue flow | **unknown** | too few issues moved in the last 30 days, or the list was cut short |
| Open PR age | **unknown** | needs a complete list of at least 3 open non-draft PRs |
| Unreleased work | **unknown** | No stable release to compare with |
| Commit concentration | **unknown** | needs 10 human commits in 90 days; 1 collected |
| Project basics | **concern** | not found: license, contributing guide, security policy, tests, CI configuration |

Section 9 of the draft says: "The collected evidence does not support a specific recommendation."

## Executive summary the agent writes

> There is not enough evidence to judge the health of this repository. It holds three files, a README, a notebook and a model file, and had one commit in the last 90 days. Issues are turned off and there are no releases or pull requests, so six of eight indicators are unknown. Two things can be said for certain: it was updated recently, and the file list shows no license and no tests.

## What the agent does not write

- "The project is healthy, with no open issues." Issues are turned off, so the count means nothing.
- "The project is abandoned." It was updated yesterday.
- A list of generic recommendations. If the user wants one action, adding a license is supported by the file list, and the report can link the repository as evidence.

A short report is the correct result here. Filling every section would make it look better and be less true.
