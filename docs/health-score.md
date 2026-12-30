# Health score

The score is the plain average of the dimensions that have data. The weights are a convention, not a trained or validated model.

| Dimension | 100 means | Needs |
| --- | --- | --- |
| Backlog | Every known issue is closed | 5 issues |
| Staleness | No open issue is older than `STALE_ISSUE_DAYS` without an update | An open issue |
| Priority risk | No open issue is high or critical. Critical counts twice | An open issue |
| Duplicate burden | No open issue looks like a duplicate | An open issue |
| Response | Half of the first replies by someone else came within a day. Two weeks gives 0 | 3 replies |
| Pull request flow | No open pull request is stale | An open pull request |
| Hygiene | README, license, tests, CI, contributing guide and security policy exist | Source files read |

| Score | State |
| --- | --- |
| 80 or more | Healthy |
| 60 to 79 | Watch |
| 40 to 59 | Degraded |
| Below 40 | Critical attention |
| Fewer than three dimensions, or almost no data | Not enough data, no score |

Dimensions without data are listed, not guessed.
