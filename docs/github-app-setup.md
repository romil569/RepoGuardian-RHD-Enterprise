# GitHub access

| Way | How |
| --- | --- |
| GitHub CLI | `gh auth login`. Best for your own computer |
| Token | `GITHUB_AUTH_MODE=token` and `GITHUB_TOKEN`. Use a fine-grained token with read access to metadata, contents, issues and pull requests |
| None | Public repositories only, about 60 requests an hour |

**GitHub App sign-in is not implemented.** The settings `GITHUB_APP_ID`, `GITHUB_APP_PRIVATE_KEY_PATH` and `GITHUB_APP_INSTALLATION_ID` are read but not used, and `GITHUB_AUTH_MODE=app` behaves like `token`.

Posting approved changes uses the GitHub CLI. It needs `GITHUB_WRITE_MODE=enabled` and an account that may write to `ALLOWED_WRITE_REPOSITORY`.
