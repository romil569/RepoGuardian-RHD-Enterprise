# Example 4: a release with possible regression signals

> **Illustrative data.** `example-org/sample-app` is invented for this example. The tables are real script output for that invented input. Nothing here describes a real project.

## Request

"We shipped 3.2.0 last week. Did it break anything, and can we ship 3.2.1?"

## Input, in short

- v3.2.0 was published 9 days ago and v3.1.4 70 days ago. The default branch has 6 newer commits.
- #412 "Jobs run twice after upgrading to 3.2.0" says it worked in 3.1.4.
- #415 "Retried jobs execute twice in 3.2.0".
- #409 "Dashboard is slow since the latest release" gives no version.
- PR #418 "Guard retry queue against double dispatch" refers to #412.

## What the rules found

| Issue | Signal | Release |
| --- | --- | --- |
| #412 | names a published release | v3.1.4, v3.2.0 |
| #415 | names a published release | v3.2.0 |
| #409 | opened shortly after a release | v3.2.0 |

| Pair | Similarity | Strength |
| --- | --- | --- |
| #412 and #415 | 0.48 | possible |

| PR | Risk | Reasons | Related tests |
| --- | --- | --- | --- |
| #418 | **high** | touches database schema or migration: migrations/0012_retry_token.sql; source changed and no test file changed; failing checks: integration | `tests/test_retry.py` |

## Answer

> Two reports, #412 and #415, say retried jobs run twice in v3.2.0, and #412 says v3.1.4 was fine. That is a strong reason to test, but it is still a correlation (**hypothesis**). Run the steps in #412 on both versions.
>
> #409 is weaker. It gives no version and no numbers, so ask for both.
>
> I would not call 3.2.1 ready yet. The proposed fix, #418, has a failing integration check, adds a migration, and changes no test. What is still unknown is whether #418 fixes #412, because no test shows it.

## Wording to avoid

| Not supported | Supported |
| --- | --- |
| "v3.2.0 broke the retry queue." | "Two reports say retries run twice in v3.2.0." |
| "#418 fixes the regression." | "#418 refers to #412. No test shows that it fixes it." |
| "The release is safe apart from this." | "No other collected issue names v3.2.0." |
