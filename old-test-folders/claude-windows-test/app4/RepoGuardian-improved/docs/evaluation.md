# Evaluation

Run it with `python -m app.evaluation` in `backend/`, or with "Run now" under Quality check in Settings.

It uses a synthetic repository (24 issues, 8 pull requests, 4 releases and a small source tree) and labels in `backend/app/evaluation/labels.py`. No language model is involved.

> **Read this first.** The same author wrote the sample, the labels and the rules. The numbers show that the rules work on a small known case and catch regressions. They do not predict accuracy on your repositories.

## Results on 30 December 2026

| Check | Cases | First run | Now |
| --- | ---: | ---: | ---: |
| Search: a right source in the top 5 | 18 | 0.944 | 1.0 |
| Search: share of right sources in the top 5 | 18 | 0.843 | 0.907 |
| Search: mean reciprocal rank | 18 | 0.88 | 0.935 |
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

Over 165 answers: 373 verified facts, all with a source, and 821 citations, all pointing to a record in the same repository. Asking again gave the same answer every time. No answer repeated the instructions that were planted in the sample.

This checks that a source exists. It does not check that a reader would agree with the conclusion. The next section does.

## Results on real repositories

On 30 December 2026 the app analyzed two public repositories, and every statement in its answers was compared with GitHub.

@REAL@

## Feedback from maintainers

`POST /api/investigations/{id}/feedback` stores corrections. `GET /api/repositories/{id}/evaluation` reports agreement once there are three labels, and says `INSUFFICIENT_LABELED_DATA` before that. This is the way to get numbers for your own repositories.
