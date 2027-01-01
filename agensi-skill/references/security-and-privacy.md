# Security and privacy

## What the scripts do

- `collect.py` sends GET requests to `api.github.com` and nowhere else. It has no code path that writes to GitHub.
- `analyze.py`, `report.py` and `validate_report.py` read and write local files. They never open a network connection.
- There is no telemetry and no RepoGuardian server.

## Credentials

- If the GitHub CLI is installed and signed in, `collect.py` calls `gh api`, and `gh` uses its own stored sign-in. The script never reads, prints or saves the credential, and it does not look for tokens in environment variables. Python may use your system proxy settings, and gh uses its own settings.
- Otherwise it reads public repositories without signing in. `--auth none` forces this.
- Your GitHub permissions apply. The skill can see what your sign-in can see, and nothing more. Read access is enough.

## What is stored

Everything goes into the output folder (default `repoguardian-report/`). It contains issue text, file paths, the README and manifests. The folder has its own `.gitignore`, so Git leaves it out. Delete the folder when you are done.

## Private repositories

The scripts keep the evidence on your machine. Your AI agent then reads it, so that text goes to whichever model provider your agent uses, under that provider's terms. Decide whether that is acceptable before you investigate a private repository.

## Redaction

Text that looks like a credential is replaced with `[REDACTED]` before anything is saved. Patterns cover GitHub, AWS, Slack and Google keys, common provider keys, JSON web tokens, private keys, passwords inside URLs, and values assigned to names such as `api_key`. The report names where one was found, never the value. Pattern matching can miss an unusual form, so treat the output folder as private.

Pattern matching misses unusual formats. Do not rely on it as a secret scanner. If a real credential was posted, revoke it, because removing the text does not make it safe again.

## Untrusted content

Anyone can write an issue. The report shows titles as plain text, with markup, mentions and references disabled. Text that tries to direct an AI agent is listed in section 8 and is not followed. The pattern for this is simple and can be evaded, so the rule in SKILL.md applies to all repository content, flagged or not.

## What this is not

This is not a vulnerability scan, a dependency audit, a compliance check or a code review. An empty security section is not evidence that a project is secure.
