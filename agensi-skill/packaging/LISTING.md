# Agensi listing text

Copy each block into the matching field at agensi.io/dashboard/submit. The text has no links to other websites, because Agensi does not allow them in what buyers read. This file is not in the ZIP.

## Name (60 characters at most)

RepoGuardian: GitHub Repository Health Investigation

## Summary (300 characters at most)

Investigate any GitHub repository and get a health report with evidence links you can check: priority issues, duplicate and incomplete reports, PR risks, release and security signals, and what to do next. Read-only. Works on public repos without an API key.

## What it does

- Ranks open issues by clear rules and shows the reason for each one
- Guides your agent to compare issues that may be duplicates, and flags bug reports that lack key details
- Rates open pull requests by what they change and suggests existing tests to run
- Links issues to releases as possible regressions, without claiming a cause
- Writes a structured report that states what is unknown
- Checks that every issue, PR, release and file it links to was really collected

## Who it's for

- **Maintainers:** a triaged backlog. Try "Which of our open issues should I handle first?"
- **Developers joining a project:** a quick orientation. Try "Explain this repo and what needs attention."
- **Reviewers:** a focused review. Try "What are the risks in PR 15?"
- **Release owners:** a list of open questions. Try "What could block our next release?"

## Description

**The problem**

Ask an AI agent whether a repository is healthy and you often get a confident answer that is hard to check. Issue numbers can be wrong, and missing data can read as good news.

**How it works**

1. A script collects issues, pull requests, releases, commits and the file list through GitHub's API. It only reads.
2. A second script applies fixed, documented rules for priority, missing details, release signals, PR risk and health indicators.
3. Your agent reads the evidence behind each result, corrects the rules where the text disagrees, and writes the summary.
4. A validator checks issue numbers and GitHub links against the collected evidence. It rejects the report if one was not collected, and warns when it cannot verify a link.

**Why not just prompt it?**

The rules give the same result for the same evidence. Gaps such as a partial issue list are recorded and must appear in the report. Each recommendation states its basis, evidence, confidence and limits.

**Known limitations**

It is not a vulnerability scanner or a line-by-line code review, and it does not run your tests. The rules match patterns and make mistakes, so the agent must read the evidence and remove wrong rows. Duplicates are judged by your agent, not by a script. Large repositories are sampled, and the report says where.

## Technical details

Four Python scripts using only the standard library. One contacts api.github.com with GET requests. The other three have no network access. Files are written to a folder named repoguardian-report in your project, and Git ignores that folder. The scripts do not look for tokens in environment variables. Python may use your system proxy settings, and the GitHub CLI uses its own settings. For private repositories, they use the GitHub CLI's own sign-in and never see the credential.

## See it in action

**Request:** We have 14 open issues in this repository. Which are duplicates, and what should we do first?

**Result (shortened, from a public test repository):**

1. Review the possible security report #4 privately. Basis: interpretation. It has the labels security-review and high-priority, and it reports a credential-like value in application logs. Confidence: medium. Limits: this is not a confirmed vulnerability.
2. Investigate #8, #10 and #11 together. Basis: hypothesis. All three say valid PNG files are rejected, and #8 says uploads worked in v1.1.0. Next step: run the same PNG through v1.1.0 and v1.2.0. Confidence: medium. Limits: similar symptoms can have different causes, so do not close any of them until the test is done.
3. Ask which build #1 means. Basis: fact. It reports a failure in version 2.1, but the newest published release is v1.2.0. Confidence: high.

Unknown: issue flow and commit concentration, because there was too little recent activity to measure.

## Compatibility note

Requires Python 3.9+ and network access to api.github.com. The GitHub CLI is optional for public repositories and required for private ones.

## Permissions to confirm

- Runs terminal commands: yes, Python, and the GitHub CLI when it is present
- Writes files: yes, in the output folder only
- Network: api.github.com only
- Agensi tools: none

## Categories (up to 3)

Code Quality & Review, Product Management, DevOps & Cloud

## Tags

github, repository health, issue triage, duplicate issues, pull request review, release readiness, open source, maintainer

## FAQ

**Can it change anything on GitHub?** No. The scripts only read. If you ask for an action, the agent shows you the exact text first.

**Do I need the RepoGuardian web app?** No. The skill works alone.

**Does it work on private repositories?** Yes, if your GitHub CLI sign-in can see them. Your AI agent's model provider will process what the agent reads.

**Why is there no overall score?** One number would hide what is unknown.

## Price

Free
