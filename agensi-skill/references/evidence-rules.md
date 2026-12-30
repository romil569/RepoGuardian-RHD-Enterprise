# Evidence rules

Use this when you are unsure how strongly to state something.

## Four kinds of claim

| Kind | Use when | Example |
| --- | --- | --- |
| Fact | A collected record states it directly | "#8 has the label `high-priority`." |
| Interpretation | You or a rule concluded it from linked evidence | "#8 and #10 may describe the same upload problem." |
| Hypothesis | It could be tested and has not been | "The failure may have started in v1.2.0. Test v1.1.0 and v1.2.0." |
| Unknown | The evidence is missing, partial or failed | "Issue response time is unknown because the issue list was cut short." |

An issue is evidence that someone reported something. It is not evidence that the report is correct. Write "#8 reports that valid PNG files are rejected", not "valid PNG files are rejected".

## Confidence

- **High:** a record states it and that section's coverage is `complete`.
- **Medium:** a rule or a careful reading supports it, and nothing collected contradicts it.
- **Low:** it rests on similar wording or timing alone.

These are judgements. Never turn them into percentages, and never describe them as accuracy.

## Borderline cases

- **Similar wording.** Two reports can share words and have different causes. Compare the symptom, the version and the trigger before calling them likely duplicates. Never recommend closing one on similarity alone.
- **Different wording.** Two reports can describe one symptom in different words. List the pair as an interpretation and name the shared symptom.
- **Timing.** An issue opened after a release is a correlation. The user may have upgraded late, or the bug may be old.
- **A version with no release.** Section 7 lists versions that reports mention but the collected releases do not include. The release may be older than the 30 collected, unpublished, or from another project. Say so. Do not guess which release was meant.
- **PR risk.** The level says how carefully to review. "High risk" never means "broken", and "low" never means "safe to merge".
- **No checks reported.** This can mean no CI, or CI that reports elsewhere. Do not write that tests failed or passed.
- **Missing files.** A security policy may exist at the organization level. Write "not found in this repository".
- **Empty results.** "No signal matched" is the strongest statement an empty list supports.
- **Labels.** A priority label shows a maintainer's decision at some point. It may be out of date.

## Citing

- Issue: `[#8](https://github.com/owner/name/issues/8)`
- Pull request: `[#15](https://github.com/owner/name/pull/15)`
- Release: `[v1.2.0](https://github.com/owner/name/releases/tag/v1.2.0)`
- File: link to the commit named at the top of the report, so the link keeps pointing at what was analyzed.

Cite a line number only if you opened the file and saw the line. The validator cannot check line numbers, and says so.

If you need an item that was not collected, rerun `collect.py` with `--issue N` or `--pr N`. Do not cite it from memory.
