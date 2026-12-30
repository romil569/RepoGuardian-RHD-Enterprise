# Architecture

```mermaid
flowchart TB
  subgraph Browser
    UI[Next.js app]
  end
  subgraph API[FastAPI]
    Guard[Token, host, size and rate checks] --> Routes
    Routes --> Answers
    Routes --> Approvals[Approvals and policy]
    Runner[Job runner or worker] --> Sync[Staged analysis]
  end
  MCP[MCP server] --> Guard
  UI --> Guard
  Sync --> GH[GitHub API]
  Approvals -->|approved only| GH
  Sync --> DB[(SQLite or PostgreSQL)]
  Answers --> DB
  Approvals --> DB
  Answers -.-> LLM[Optional language model]
```

## From repository to answer

1. **Read.** An analysis runs in ten stages: check the repository, issues, pull requests, releases, commits, source files, search index, triage and health, diagram, and a check that every source exists. Every stage is saved, so it can resume after an interruption. Reading has limits, and a reached limit is reported.
2. **Understand the code.** The source tree is downloaded and never executed. Python is parsed. JavaScript, TypeScript, Java, Go and others are read with patterns, which can miss unusual code. The result is a list of parts, symbols and imports.
3. **Index.** Issues, pull requests, comments, releases, documents and code go into one index per repository.
4. **Judge.** Fixed rules rate issues and pull requests, and compute health, release and maintenance checks. Each result lists its reasons.
5. **Answer.** A question is matched to one kind of analysis: first by fixed rules, then by comparing it with about 350 example questions, then by a connected model if there is one. An uncertain match is labelled as a guess. When nothing fits, it becomes a search. Facts must cite a record in the same repository.
6. **Rephrase, if a model is connected.** The model sees only the selected evidence. Its text is dropped if it cites an unknown source or contains a new number.

## From finding to GitHub

An investigation can suggest a comment or a label. It waits under Approvals. After your approval the server checks again: writes are on, this is the allowed repository, the text and label are allowed, and it was not posted before. Every step is written to the audit log.

## Agents

`platform/agent_supervisor.py` runs up to eight read-only agents for repository, issues, pull requests, code, releases, security, evidence and policy. Each calls a real function and records its result. They are fixed steps, not independent language models.

## Storage

SQLite is enough for one person. PostgreSQL is used for the hosted version and the container setup. Search runs in the application on both, so no vector database is needed.
