# Example 2: duplicate and incomplete issues

> **Real run** on `romil569/RepoGuardian-Demo`, a public test repository whose issues are fictional.

## Request

"We have 14 open issues. Which are duplicates, and which need more information?"

## What the rules found

| Pair | Similarity | Strength | Shared terms |
| --- | --- | --- | --- |
| #8 and #10 | 0.34 | possible | file, png, upload, under, refactor, mb |

| Issue | Details not found in the text |
| --- | --- |
| #3 Application is not working | steps to reproduce, expected and actual behaviour, version or environment, error output or code |
| #10 PNG upload fails for small files | the same four |
| #11 Valid image attachments rejected as unsupported | the same four |

## What the agent corrects

The rules compare words, so they are a starting point. After reading the issues, the agent makes three changes:

1. **Adds a pair.** #10 "PNG upload fails for small files" and #11 "Valid image attachments rejected as unsupported" describe the same symptom in different words. The rules scored them below the threshold.
2. **Softens a flag.** #10 and #11 do say what was expected. They lack the version, the environment and exact steps, so the agent asks only for those.
3. **Keeps one apart.** #6 is also about uploads, but it reports freezing on files over the size limit. It is not grouped with the others.

## Resulting recommendation

> **Investigate #8, #10 and #11 together**
>
> - **Basis:** Hypothesis
> - **Why:** All three say valid PNG files are rejected, and #8 says uploads worked in v1.1.0. Next step: run the same PNG through both releases.
> - **Confidence:** Medium
> - **Limits:** Similar symptoms can have different causes, and the link to v1.2.0 is a correlation. Do not close any of them until the test is done.

## A question for the reporter of #3

Offer this as text for the user to post. The skill never posts it.

> Thanks for the report. Could you tell us which version you use, what you did just before it stopped working, and what you saw, including any error message?
