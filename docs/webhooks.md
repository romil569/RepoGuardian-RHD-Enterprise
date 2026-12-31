# Webhooks

`POST /api/github/webhooks` receives `issues`, `issue_comment`, `pull_request`, `pull_request_review`, `push` and `release` events. The older `/api/github/webhook` also works.

1. Set `GITHUB_WEBHOOK_SECRET` to a long random value.
2. In the GitHub repository settings, add a webhook with that address, the same secret and the type `application/json`.

Without a secret, webhooks are refused. `ALLOW_UNSIGNED_WEBHOOKS=true` exists for local tests and has no effect in public mode.

The event's content is not used as data. It only starts a refresh, which reads the change from GitHub. Events for repositories that are not connected are accepted and ignored. Refreshes need the job runner, so they do not run on Vercel.

This is covered by automated tests. A real delivery from GitHub was not tried.
