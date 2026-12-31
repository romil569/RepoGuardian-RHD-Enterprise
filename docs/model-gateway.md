# Language models

RepoGuardian works without a language model. A connected one rephrases an answer that is already complete. When no rule or example fits a question, it may also pick one analysis from a fixed list.

| Provider | Setting | State |
| --- | --- | --- |
| Ollama | `OLLAMA_BASE_URL`, `OLLAMA_MODEL` | Tested against a stand-in |
| Groq | `GROQ_API_KEY`, `GROQ_MODEL` | Tested against a stand-in |
| OpenRouter | `OPENROUTER_API_KEY`, `OPENROUTER_MODEL` | Tested against a stand-in |
| OpenAI | `OPENAI_API_KEY`, `OPENAI_MODEL` | Tested against a stand-in |

None was tried with the real service in this version. Model names change, so check that your provider still offers the configured one.

They are tried in the order of `AI_PROVIDER_PRIORITY`. After repeated errors a provider is paused for a while. If all fail, you get the answer built by rules, and Settings shows the state of each provider.

Private repositories are sent only to Ollama, unless `ALLOW_EXTERNAL_MODEL_FOR_PRIVATE_REPOS=true`.
