# RepoGuardian: GitHub Repository Health Investigation

Give your AI coding agent a GitHub repository. Get back a health report in which every claim links to the issue, pull request, release or file behind it.

Four small Python scripts collect the evidence, apply fixed rules, draft the report and check its citations. Your agent reads the evidence and writes the judgement. The skill is read-only and never changes anything on GitHub.

## Requirements

- An agent that supports the SKILL.md format and can run Python, such as Claude Code, Codex or Cursor.
- Python 3.9 or newer. Nothing to install with pip.
- Network access to `api.github.com`.
- For private repositories, the GitHub CLI, signed in with `gh auth login`. It also raises the anonymous limit of 60 requests an hour.

You do not need the RepoGuardian web application or an API key.

## Install

Unzip into a folder named `repoguardian-github-health` in the place your agent looks for skills:

| Agent | All projects | One project |
| --- | --- | --- |
| Claude Code | `~/.claude/skills/` | `.claude/skills/` |
| Codex | `~/.agents/skills/` | `.agents/skills/` |
| Cursor | `~/.cursor/skills/` or `~/.agents/skills/` | `.cursor/skills/` or `.agents/skills/` |

On Windows, `~` is your user folder, such as `C:\Users\you`.

## Use

Ask in your own words:

- "Check the health of owner/name."
- "Which open PRs in owner/name are risky?"
- "Are any issues in this repo duplicates?"

## Try it offline

`examples/sample-run/` holds real collected evidence, so you can see the rules work without a network:

```bash
python3 scripts/analyze.py examples/sample-run/evidence.json --out findings.json
python3 scripts/validate_report.py examples/sample-run/report.md
```

## Limits

It reads metadata, issue text and file names, not every line of code. It does not scan for vulnerabilities or run your tests. Large repositories are sampled, and the report says where. See `references/`.

MIT license.
