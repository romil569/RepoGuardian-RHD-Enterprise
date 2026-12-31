# Evaluation

Run it with `python -m app.evaluation` in `backend/`, or with "Run now" under Quality check in Settings.

It uses a synthetic repository (24 issues, 8 pull requests, 4 releases and a small source tree) and labels in `backend/app/evaluation/labels.py`. No language model is involved.

> **Read this first.** The same author wrote the sample, the labels and the rules. The numbers show that the rules work on a small known case and catch regressions. They do not predict accuracy on your repositories.

## Results on 30 December 2026

| Check | Cases | First run | Now |
| --- | ---: | ---: | ---: |
| Search: a right source in the top 5 | 18 | 0.944 | 1.0 |
| Search: share of right sources in the top 5 | 18 | 0.843 | 0.926 |
| Search: mean reciprocal rank | 18 | 0.88 | 0.944 |
| Issue category | 22 | 0.909 | 0.955 |
| Security reports, precision and recall | 4 | 1.0, 1.0 | 1.0, 1.0 |
| Duplicates, precision and recall | 2 | 0.5, 0.5 | 1.0, 1.0 |
| Missing information, precision and recall | 2 | 1.0, 1.0 | 1.0, 1.0 |
| Priority order, pairs in the right order | 14 | 0.929 | 1.0 |
| Pull request risk order | 5 | 1.0 | 1.0 |
| Failure handling (rate limit, lost connection, provider errors and similar) | 9 | 9 | 9 |

Rules were improved after the first run, so the last column describes a sample that they have seen. Categories with 2 to 5 cases are far too small for a percentage to mean much.

### Understanding the question

| New questions, never used for tuning | Right analysis | Right one chosen or suggested |
| --- | ---: | ---: |
| Before this work: 20 English | 9 | not measured |
| 40 English | 34 | 38 |
| 10 Hinglish | 8 | 10 |

The last two rows are the first measurement on questions that were written after the rules were finished. One wrong refusal that it showed was then fixed, so the check in the app now reports 35 of 40. The questions the rules have seen are all matched, which only shows that nothing broke.

The same author wrote the questions and the examples. Expect a lower share with other people's wording. When the app is unsure, it says that it guessed and offers other questions.

### Sources

Over 165 answers: 374 verified facts, all with a source, and 822 citations, all pointing to a record in the same repository. Asking again gave the same answer every time. No answer repeated the instructions that were planted in the sample.

This checks that a source exists. It does not check that a reader would agree with the conclusion. The next section does.

## Results on real repositories

On 30 December 2026 the app analyzed four public repositories on Windows. The number of open issues and open pull requests matched GitHub in all four. Then every distinct statement in the answers to 9 to 11 questions per repository was compared with GitHub.

| Repository | First time | After fixing what was found |
| --- | ---: | ---: |
| `expressjs/express`, never seen before | **57 of 73 correct (78%)** | Causes of 7 errors fixed, not measured again |
| `httpie/cli`, never seen before | **48 of 65 correct (74%)** | 63 of 65 |
| `psf/requests` | 83 of 99 correct (84%) | 72 of 79. More was fixed after that, not measured again |
| `romil569/RepoGuardian-Demo` | - | 46 of 46 |

**Use the "first time" column to judge a new repository: about 3 of 4 statements were right.** The last column looks better because the rules were corrected with exactly these repositories.

The marks come from one reader, an AI agent, not from the maintainers. The rules of marking became stricter between the runs, so the numbers are not exactly comparable.

What was right and what was not:

- Counts, dates, releases, files and links were nearly always right.
- The remaining errors are mostly judgments: whether two issues are really the same bug, whether a report lacks details, and why a pull request is risky.
- "Which file handles X?" sometimes puts the right file second or lower.
- Items can be missed. In `expressjs/express`, two problems tied to version 5 were not found.

## The health report: facts and possible statements

On 30 and 31 December 2026 every statement of 15 reports was checked against GitHub's own data and the source at the same commit. Each round used five repositories that the app had never seen, and rules that were frozen before the scan. After each round the causes of the errors were fixed, so no repository was used twice.

| Round | Repositories | "Fact" correct | "Possible" correct | Left out as too weak |
| --- | --- | ---: | ---: | ---: |
| 1 | click, commander.js, fd, cobra, sinatra | 69 of 73 (94.5%) | 34 of 55 (62%) | 9 |
| 2 | axios, ripgrep, gin, jekyll, rich | 66 of 73 (90.4%) | 60 of 79 (76%) | 44 |
| 3 | typer, Chart.js, clap, chi, rack | 65 of 71 (91.5%) | 41 of 52 (79%) | 35 |
| Together | 15 repositories | **200 of 217 (92.2%)** | **135 of 186 (72.6%)** | 88 |

**The goal of 95% correct facts was not reached in any round.** All 6 wrong facts of round 3 were of two kinds: how many files import a file (3), and which files a project does not have (3). Both kinds now carry the label "interpretation" and count as possible. The other 64 facts of round 3 were correct. No new repository was checked after this change, so there is no measured number for the version you use now.

"Possible" statements are judgments, and about 1 in 4 was wrong. The report lists them apart from the facts, with "Check this yourself" beside each one.

On 31 December the kinds that were wrong most often were removed. In round 3 these were: issues that only sound alike (4 of 5 wrong), priorities that rested on them (3 of 3 wrong), and the file where reading can start (1 of 3 wrong). Only issues with the same title are still called possible duplicates in the report. Without these kinds, 39 of the 42 remaining possible statements of round 3 were right. This is not a new measurement, because the rule was made after seeing the errors. **Until somebody checks new repositories, expect 72.6%.**

The Duplicates filter on the Issues page and the answer to "Show duplicate issues" still list issues that sound alike. Both say that you have to check them.

One reader marked all statements: the AI agent that wrote the rules. The maintainers did not check them.

## Fixing bugs with HDR and a local model

In a small test repository made for this purpose, on 20 small bugs, `qwen3.5:4b` in Fast corrected 13 and `qwen3.5:9b` in Careful 16. No wrong fix passed in these runs, but one did in the round before. The tables with all models and times are in [hdr.md](hdr.md).

## Feedback from maintainers

`POST /api/investigations/{id}/feedback` stores corrections. `GET /api/repositories/{id}/evaluation` reports agreement once there are three labels, and says `INSUFFICIENT_LABELED_DATA` before that. This is the way to get numbers for your own repositories.
