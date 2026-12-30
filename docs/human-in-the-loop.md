# Approvals

1. An investigation finds that a comment or label would help.
2. The suggestion appears under Approvals, with the exact text.
3. You approve or reject it, with an optional reason.
4. After approval, the server checks its rules again and posts it.
5. The audit log records each step.

With writes off, which is the default, only rejecting works in the app. "Approve and post" is disabled, because nothing could be posted. A newer investigation of the same issue replaces an open suggestion.

The approver is recorded as `local-maintainer`, because there are no user accounts. The rules are in [github-action-safety.md](github-action-safety.md).
