# Privacy

## What is stored, and where

Repository details, issues, comments, pull requests, releases, commits, excerpts of source files, your questions and the answers. They are stored in your own database: an SQLite file in `backend\`, or the PostgreSQL database you configure. Known secret patterns, such as access tokens and private keys, are masked before issues, comments, commits and conversations are stored, and in anything sent to a language model. Files such as `.env` and private keys are not read, only reported by name.

"Remove" on the Repositories page deletes a repository and everything derived from it. The audit log keeps a line that this happened.

## What leaves your computer

| To | What | When |
| --- | --- | --- |
| GitHub | Requests for the repositories you add. Approved comments and labels, if you turned writes on | When you analyze, refresh or approve |
| Ollama | The question and the selected evidence. Local, unless you set another address | When Ollama is running |
| Groq, OpenRouter or OpenAI | The question and the selected evidence | Only with your key. Never for private repositories, unless `ALLOW_EXTERNAL_MODEL_FOR_PRIVATE_REPOS=true` |

A repository counts as private until GitHub says that it is public. There is no telemetry, and the project has no analytics.

## In the browser

The browser keeps a random id, your theme and the selected repository. An access token is kept for the open tab only. API keys and GitHub tokens never reach the browser.

## On a public deployment

Private repositories are refused. The operator can read every stored question, so do not enter anything confidential.
