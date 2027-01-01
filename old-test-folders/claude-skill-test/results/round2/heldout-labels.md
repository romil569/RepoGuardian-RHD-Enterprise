# Held-out labels (scripts frozen first; no code changed afterwards)
Right / debatable / wrong. Read by hand; Celery duplicate texts read in full from GitHub because stored bodies are cut at 4,000 characters.

| Rule | pallets/click | celery/celery | Together |
|---|---|---|---|
| Duplicate pairs | 0 listed | 0 / 1 / 9 | 0 / 1 / 9 of 10 |
| Security | 0 listed | 1 / 0 / 0 | 1 / 0 / 0 of 1 |
| Release signals | 2 / 0 / 2 | 3 / 2 / 5 | 5 / 2 / 7 of 14 |
| Missing details | 0 / 1 / 1 | 5 / 6 / 3 | 5 / 7 / 4 of 16 |
| PR reasons | 25 / 1 / 1 (8 open PRs) | 11 / 1 / 1 (10 PRs) | 36 / 2 / 2 of 40 |

## Duplicates, celery
Debatable: 6976/10783. Wrong: 6183/9811, 8289/10554, 6183/6348, 7708/8845, 6199/9390, 6183/7708, 7913/9811, 6541/8182, 6778/9402.
Missed, click: 3914/3937 (score 0.13).
## Security, celery
Right: 11243. Missed: 4266 (PID files created after dropping privileges).
## Release
click right: 2614, 1322. Wrong: 2740, 2033.
celery right: 11308, 11263, 7139. Debatable: 7173, 6393. Wrong: 11055, 11099, 10969, 6482, 5487.
Missed, celery: 6183, 6541, 6199, plus 12 of the 15 issues labelled "Issue Type: Regression" by the project (11038, 11266, 7792, 7517, 3802, 7272, 4084, 11216, 11092, 11045, 11189, 8168).
## Missing details
click debatable: 1370. Wrong: 3930.
celery right: 4843, 6089, 2620, 9631, 9882. Debatable: 3430, 7007, 7582, 7686, 8405, 9397. Wrong: 4627, 9719, 6821.
## PR reasons (wrong or debatable only)
click 3943 "no test file changed" wrong (only docs/conf.py). click 3859 same reason debatable (mostly type hints).
celery 11286 same reason wrong (only help text). celery 11290 "a reviewer requested changes" debatable (reviewer is a contributor, not a maintainer).

# Tuning set, PR reasons (rule not changed after step A)
requests 20 / 1 / 1 of 22 (round 1: 17 / 2 / 3). Wrong: 7439 (docstring only). Debatable: 6675 (reviewer has no role in the project).
pandas 16 / 6 / 0 of 22. Debatable: "failing checks: Pyodide build" as the only failure on 68312, 73367, 73368, 73372, 73386, 73393 (that check fails on all 20 PRs read).
