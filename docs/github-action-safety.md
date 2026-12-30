# Safety of GitHub changes

Writes are off by default. When you turn them on, a change is posted only if all of this is true:

- You approved that exact suggestion.
- The repository is `ALLOWED_WRITE_REPOSITORY`.
- It is a comment or one of these labels: `possible-duplicate`, `needs-info`, `high-priority`, `security-review`, `documentation`, `maintenance`.
- The comment is not too long and does not ask for sensitive details.
- The same change was not posted before.

A failed or blocked change is shown with its reason. RepoGuardian cannot close issues, merge pull requests, change branches or delete anything on GitHub. It has no code for that.

Automated tests use a synthetic GitHub. No real comment or label was posted in this work.
