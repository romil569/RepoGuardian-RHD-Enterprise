# Privacy

## What is stored, and where

Repository details, issues, comments, pull requests, releases, commits, excerpts of source files, your questions and the answers. They are stored in your own database: an SQLite file in `backend\`, or the PostgreSQL database you configure. Known secret patterns, such as access tokens and private keys, are masked before issues, comments, commits and conversations are stored, and in anything sent to a language model. Files such as `.env` and private keys are not read, only reported by name.

"Remove" on the Repositories page deletes a repository and everything derived from it. The audit log keeps a line that this happened.

## What leaves your computer

| To | What | When |
| --- | --- | --- |
| GitHub | Requests for the repositories you add. Approved comments and labels, if you turned writes on | When you analyze, refresh or approve |
| Ollama | The question and the selected evidence. Local, unless you set another address | When Ollama is running and has the chosen model |
| Ollama, for HDR | Findings, and parts of the code in the copy you chose. Always this computer, never a cloud model | Only after you press Connect HDR |
| GitHub, for HDR | A download of the public repository | Only when you press Get a copy for HDR |
| Groq, OpenRouter or OpenAI | The question and the selected evidence | Only with your key. Never for private repositories, unless `ALLOW_EXTERNAL_MODEL_FOR_PRIVATE_REPOS=true` |

A repository counts as private until GitHub says that it is public. RepoGuardian has no telemetry and no analytics. Next.js, which runs the web app, would report its own usage to its maker. RepoGuardian's start commands turn that off.

## What HDR keeps

HDR keeps the findings, its plan, your approvals, test output, fix reports and patch files in `hdr-work\` in the project folder. Its fixes are local git branches in the copy that you chose. Nothing is pushed. Removing a repository in the app deletes its files there. Copies in `hdr-work\clones\` stay until you delete them.

HDR runs the project's tests only after you allow it. Those tests are that project's own code. RepoGuardian cannot control what they send or change.

## In the browser

The browser keeps a random id, your theme and the selected repository. An access token is kept for the open tab only. API keys and GitHub tokens never reach the browser.

## On a public deployment

Private repositories are refused. The operator can read every stored question, so do not enter anything confidential.
