# Example 3: a pull request with potential impact

> **Real run** on `romil569/RepoGuardian-Demo`, a public test repository.

## Request

"Is PR 15 safe to merge?"

## Command

```bash
python3 "SKILL_DIR/scripts/collect.py" romil569/RepoGuardian-Demo --pr 15 --out repoguardian-report
```

`--pr 15` also collects the patch.

## What the rules found

| PR | Risk | Reasons | Related tests |
| --- | --- | --- | --- |
| #15 Refactor authentication middleware | **medium** | touches authentication or permissions: src/repoguardian_demo/auth.py; source changed and no test file changed | `tests/test_auth.py` |

True of every PR read: no approving review yet; no check runs were reported for the head commit.

## What the patch shows

```diff
+MIN_PASSWORD_LENGTH = 8
...
-    valid = "@" in normalized and has_supported_domain(normalized) and len(password) >= 8
+    valid = "@" in normalized and has_supported_domain(normalized) and len(password) >= MIN_PASSWORD_LENGTH
```

## Answer

> PR 15 is rated medium because it changes the login check and no test changed with it. The patch itself is small. It moves the number 8 into a named constant, and I see no change in behaviour (**interpretation**, from reading the patch).
>
> Before merging, run `tests/test_auth.py`, because GitHub reports no checks for this PR. A test with 7 and 8 character passwords would protect the boundary. I have not run any code, so I cannot tell you it is safe.

The rule and the reader disagree here, and the answer says so. The rule sees which file changed. The reader sees what changed in it.
