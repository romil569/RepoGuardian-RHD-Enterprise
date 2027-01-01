# Repository health report: romil569/RepoGuardian-Demo

Evidence collected 2026-12-30 10:06 UTC from [romil569/RepoGuardian-Demo](https://github.com/romil569/RepoGuardian-Demo) at commit `9a887363c0b3`. Read-only: nothing in the repository was changed.

## 1. Executive summary

This is a small Python sample application with login and image upload helpers. Its README says the issues, releases and pull requests are fictional and exist for testing. Nobody has answered the backlog: all 14 open issues have no comments, and all 4 open PRs are 132 days old. Look first at [#4](https://github.com/romil569/RepoGuardian-Demo/issues/4), a labelled security report about a key in application logs, and then at the upload reports around [#8](https://github.com/romil569/RepoGuardian-Demo/issues/8). The biggest gap is testing: no check runs were reported for any PR, so nothing here shows whether the changes work.

## 2. Repository overview

**Fact.** [`README.md`](https://github.com/romil569/RepoGuardian-Demo/blob/9a887363c0b3d1f63e0f8ebb1d1aa0d958097dfb/README.md) describes a demonstration repository for Python 3.12 or newer, installed from [`requirements.txt`](https://github.com/romil569/RepoGuardian-Demo/blob/9a887363c0b3d1f63e0f8ebb1d1aa0d958097dfb/requirements.txt) and tested with pytest. The only pinned dependency is `pytest==8.4.1`.

**Interpretation, from file names and the collected patches.** There are two independent parts. [`src/repoguardian_demo/auth.py`](https://github.com/romil569/RepoGuardian-Demo/blob/9a887363c0b3d1f63e0f8ebb1d1aa0d958097dfb/src/repoguardian_demo/auth.py) validates logins, and [`src/repoguardian_demo/uploads.py`](https://github.com/romil569/RepoGuardian-Demo/blob/9a887363c0b3d1f63e0f8ebb1d1aa0d958097dfb/src/repoguardian_demo/uploads.py) decides whether an image may be uploaded. Each has one test file. No collected evidence shows the two parts calling each other, and the tree has no web server or user interface, although several issues mention forms and screens.

| Fact | Value |
| --- | --- |
| Description | Safe demonstration repository for RepoGuardian AI maintainer assistant. |
| Primary language | Python |
| License | none detected by GitHub |
| Default branch | `main` |
| State | public, active |
| Open issues / open PRs | 14 / 4 |
| Files / test files | 8 / 2 |
| Source files | 5 .py |
| Top level | `src/`, `tests/`, `CHANGELOG.md`, `README.md`, `requirements.txt` |

## 3. Repository health indicators

Each row is a separate measurement. There is no combined score, because one number would hide which parts are unknown.

| Indicator | State | Measured | Rule |
| --- | --- | --- | --- |
| Recent development | **watch** | last push 132 days ago | watch at 90 days, concern at 365 |
| Stale open issues | **concern** | 14 of 14 not updated for 90+ days | watch at 40%, concern at 70% |
| Unanswered issues | **concern** | 14 of 14 open 14+ days with no comment | watch at 30%, concern at 60% |
| Issue flow | **unknown** | too few issues moved in the last 30 days, or the list was cut short | - |
| Open PR age | **concern** | median 132 days across 4 open non-draft PRs | watch at 30 days, concern at 90 |
| Unreleased work | **ok** | 0 commits on main since v1.2.0 (132 days ago) | watch at 120 days with unreleased commits, concern at 365 |
| Commit concentration | **unknown** | needs 10 human commits in 90 days; 0 collected | - |
| Project basics | **concern** | not found: license, contributing guide, security policy, CI configuration | watch at 2 missing, concern at 4 |

## 4. Key issues

| Tier | Issue | Kind | Why it is here | Age |
| --- | --- | --- | --- | --- |
| P1 | [#4](https://github.com/romil569/RepoGuardian-Demo/issues/4) API key appears in application logs | bug (label) | security signal: security label, sensitive data exposure wording; maintainer label: high-priority | 132 days |
| P1 | [#8](https://github.com/romil569/RepoGuardian-Demo/issues/8) File upload stopped working after v1.2.0 | bug (label) | maintainer label: high-priority; possible regression, names a published release (v1.1.0, v1.2.0) | 132 days |
| P1 | [#1](https://github.com/romil569/RepoGuardian-Demo/issues/1) Login fails after version 2.1 | bug (label) | maintainer label: high-priority | 132 days |

3 of 14 collected open issues matched a priority rule.

## 5. Duplicate and incomplete issue signals

| Pair | Similarity | Strength | Shared terms |
| --- | --- | --- | --- |
| [#8](https://github.com/romil569/RepoGuardian-Demo/issues/8) and [#10](https://github.com/romil569/RepoGuardian-Demo/issues/10) | 0.34 | possible | file, png, upload, refactor, under, mb |

Reading the reports adds these pairs, which word matching missed or ranked low:

- **Interpretation:** [#10](https://github.com/romil569/RepoGuardian-Demo/issues/10) and [#11](https://github.com/romil569/RepoGuardian-Demo/issues/11) both say valid PNG images are rejected as unsupported. [#8](https://github.com/romil569/RepoGuardian-Demo/issues/8) says the same about PNG files after [v1.2.0](https://github.com/romil569/RepoGuardian-Demo/releases/tag/v1.2.0). These three are the likeliest duplicates.
- **Interpretation:** [#1](https://github.com/romil569/RepoGuardian-Demo/issues/1) and [#2](https://github.com/romil569/RepoGuardian-Demo/issues/2) both describe login trouble after an update, and [#2](https://github.com/romil569/RepoGuardian-Demo/issues/2) says it sounds similar to the login problem. The symptoms differ, an error message in one and a blank screen in the other, so compare them before linking them.
- [#6](https://github.com/romil569/RepoGuardian-Demo/issues/6) also concerns uploads, but it is about freezing on files over the size limit. It looks separate.

The table below is a pattern match. [#10](https://github.com/romil569/RepoGuardian-Demo/issues/10) and [#11](https://github.com/romil569/RepoGuardian-Demo/issues/11) do state what was expected, so ask them only for the version, the environment and the exact steps.

| Issue | Details not found in the text |
| --- | --- |
| [#3](https://github.com/romil569/RepoGuardian-Demo/issues/3) Application is not working | steps to reproduce, expected and actual behaviour, version or environment, error output or code |
| [#10](https://github.com/romil569/RepoGuardian-Demo/issues/10) PNG upload fails for small files | steps to reproduce, expected and actual behaviour, version or environment, error output or code |
| [#11](https://github.com/romil569/RepoGuardian-Demo/issues/11) Valid image attachments rejected as unsupported | steps to reproduce, expected and actual behaviour, version or environment, error output or code |

## 6. Pull request risks

| PR | Risk | Reasons | Related tests | Not known |
| --- | --- | --- | --- | --- |
| [#15](https://github.com/romil569/RepoGuardian-Demo/pull/15) Refactor authentication middleware | **medium** | touches authentication or permissions: src/repoguardian\_demo/auth.py; source changed and no test file changed | [`tests/test_auth.py`](https://github.com/romil569/RepoGuardian-Demo/blob/9a887363c0b3d1f63e0f8ebb1d1aa0d958097dfb/tests/test_auth.py) | no check runs were reported for the head commit; no approving review yet |
| [#16](https://github.com/romil569/RepoGuardian-Demo/pull/16) Improve large image upload handling | **medium** | source changed and no test file changed; changes the same source files as open PR &#35;18 | [`tests/test_uploads.py`](https://github.com/romil569/RepoGuardian-Demo/blob/9a887363c0b3d1f63e0f8ebb1d1aa0d958097dfb/tests/test_uploads.py) | no check runs were reported for the head commit; no approving review yet |
| [#18](https://github.com/romil569/RepoGuardian-Demo/pull/18) fix: improve error messages for unsupported file types (&#35;13) | **low** | changes the same source files as open PR &#35;16 | [`tests/test_uploads.py`](https://github.com/romil569/RepoGuardian-Demo/blob/9a887363c0b3d1f63e0f8ebb1d1aa0d958097dfb/tests/test_uploads.py) | no check runs were reported for the head commit; no approving review yet |
| [#17](https://github.com/romil569/RepoGuardian-Demo/pull/17) Fix README installation typo | **low** | no risk rule matched | none matched by name | no check runs were reported for the head commit; no approving review yet |

Risk says how carefully to review a change. It does not say the change is wrong.

## 7. Release-related observations

Latest releases: [v1.2.0](https://github.com/romil569/RepoGuardian-Demo/releases/tag/v1.2.0) (2026-08-19), [v1.1.0](https://github.com/romil569/RepoGuardian-Demo/releases/tag/v1.1.0) (2026-08-19), [v1.0.0](https://github.com/romil569/RepoGuardian-Demo/releases/tag/v1.0.0) (2026-08-19).

`main` is [0 commits ahead of v1.2.0](https://github.com/romil569/RepoGuardian-Demo/compare/v1.2.0...main), touching 0 files.

| Issue | Signal | Release | Mentioned version with no matching release |
| --- | --- | --- | --- |
| [#8](https://github.com/romil569/RepoGuardian-Demo/issues/8) | names a published release | [v1.1.0](https://github.com/romil569/RepoGuardian-Demo/releases/tag/v1.1.0), [v1.2.0](https://github.com/romil569/RepoGuardian-Demo/releases/tag/v1.2.0) | - |
| [#2](https://github.com/romil569/RepoGuardian-Demo/issues/2) | change wording only | - | - |
| [#1](https://github.com/romil569/RepoGuardian-Demo/issues/1) | change wording only | - | 2.1 |

These are correlations in wording and timing. None of them shows that a release caused a problem.

## 8. Security-related signals

This is a reading of issue text and file names. It is not a vulnerability scan, and an empty list is not evidence of security.

- Issues with security labels or wording: [#4](https://github.com/romil569/RepoGuardian-Demo/issues/4). Handle them privately.

## 9. Prioritized recommendations

### R1. Review the possible security report [#4](https://github.com/romil569/RepoGuardian-Demo/issues/4) privately

- **Basis:** Interpretation
- **Why:** It has the labels `security-review` and `high-priority`, and it reports a credential-like value in application logs.
- **Evidence:** [#4](https://github.com/romil569/RepoGuardian-Demo/issues/4)
- **Confidence:** Medium
- **Limits:** The report says it contains no real secret. This is not a confirmed vulnerability. Keep details out of public comments.

### R2. Investigate [#8](https://github.com/romil569/RepoGuardian-Demo/issues/8), [#10](https://github.com/romil569/RepoGuardian-Demo/issues/10) and [#11](https://github.com/romil569/RepoGuardian-Demo/issues/11) together

- **Basis:** Hypothesis
- **Why:** All three say valid PNG files are rejected, and [#8](https://github.com/romil569/RepoGuardian-Demo/issues/8) says uploads worked in v1.1.0. Next step: run the same PNG through both releases.
- **Evidence:** [#8](https://github.com/romil569/RepoGuardian-Demo/issues/8), [#10](https://github.com/romil569/RepoGuardian-Demo/issues/10), [#11](https://github.com/romil569/RepoGuardian-Demo/issues/11), [v1.1.0](https://github.com/romil569/RepoGuardian-Demo/releases/tag/v1.1.0), [v1.2.0](https://github.com/romil569/RepoGuardian-Demo/releases/tag/v1.2.0)
- **Confidence:** Medium
- **Limits:** Similar symptoms can have different causes, and the link to v1.2.0 is a correlation. Do not close any of them until the test is done.

### R3. Decide between [#16](https://github.com/romil569/RepoGuardian-Demo/pull/16) and [#18](https://github.com/romil569/RepoGuardian-Demo/pull/18) before merging either

- **Basis:** Interpretation
- **Why:** Both change [`src/repoguardian_demo/uploads.py`](https://github.com/romil569/RepoGuardian-Demo/blob/9a887363c0b3d1f63e0f8ebb1d1aa0d958097dfb/src/repoguardian_demo/uploads.py) to explain rejected uploads. [#18](https://github.com/romil569/RepoGuardian-Demo/pull/18) also changes [`tests/test_uploads.py`](https://github.com/romil569/RepoGuardian-Demo/blob/9a887363c0b3d1f63e0f8ebb1d1aa0d958097dfb/tests/test_uploads.py), and [#16](https://github.com/romil569/RepoGuardian-Demo/pull/16) changes no test. The collected patch for [#16](https://github.com/romil569/RepoGuardian-Demo/pull/16) adds a helper that nothing else in that patch calls.
- **Evidence:** [#16](https://github.com/romil569/RepoGuardian-Demo/pull/16), [#18](https://github.com/romil569/RepoGuardian-Demo/pull/18)
- **Confidence:** Medium
- **Limits:** No code was run, and the patch for the second PR was not collected.

### R4. Ask which build [#1](https://github.com/romil569/RepoGuardian-Demo/issues/1) means

- **Basis:** Fact
- **Why:** It reports a login failure in version 2.1. The newest published release is [v1.2.0](https://github.com/romil569/RepoGuardian-Demo/releases/tag/v1.2.0), and no release named 2.1 was collected.
- **Evidence:** [#1](https://github.com/romil569/RepoGuardian-Demo/issues/1), [v1.2.0](https://github.com/romil569/RepoGuardian-Demo/releases/tag/v1.2.0)
- **Confidence:** High
- **Limits:** The version may be a typing error or an unpublished build. The report does not say.

## 10. Supporting evidence

| Evidence | Status | Note |
| --- | --- | --- |
| pull requests | complete | 4 open PRs collected |
| issues | complete | 14 open issues collected |
| recent activity | complete | - |
| releases | complete | 3 most recent releases |
| commits | complete | 0 commits in 90 days |
| source tree | complete | 8 files |
| unreleased changes | complete | GitHub lists at most 300 changed files here |
| key files | complete | README and root manifests only |
| pull request details | complete | changed files read for 4 of 4 collected PRs. |
| requested items | complete | - |

Files read: [`README.md`](https://github.com/romil569/RepoGuardian-Demo/blob/9a887363c0b3d1f63e0f8ebb1d1aa0d958097dfb/README.md), [`requirements.txt`](https://github.com/romil569/RepoGuardian-Demo/blob/9a887363c0b3d1f63e0f8ebb1d1aa0d958097dfb/requirements.txt).


## 11. Limitations and confidence

- **Fact** means a GitHub record states it. **Interpretation** means a rule or a reader drew it from linked evidence. **Hypothesis** means it still needs a test. **Unknown** means the evidence is missing.
- Confidence is a judgement (High, Medium or Low), not a measured accuracy.
- No repository code was run. Source files were listed, not reviewed line by line.
- Dependencies were not checked against a vulnerability database.
- Incomplete evidence: none, within the collection limits above.
- Indicators that could not be measured: Issue flow, Commit concentration.
