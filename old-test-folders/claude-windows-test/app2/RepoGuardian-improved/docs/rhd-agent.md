# RHD, the Repository Health Director

RHD answers questions about one repository and suggests what to do. A person decides.

## Kinds of questions

Overview, architecture, health, priorities, full review, one issue, one pull request, pull request risks, duplicates, security reports, missing information, release checks, maintenance, weekly brief and waiting approvals. Anything else becomes a search of the repository.

The match is made by rules. New wordings often end up as a search, see [evaluation.md](evaluation.md). Naming the subject helps, for example "Is it ready for a release?".

## Parts of an answer

| Part | Meaning |
| --- | --- |
| Verified facts | Taken from stored GitHub data, each with a source |
| Interpretations | What a rule concludes from facts, with the reason |
| Hypotheses | Possible explanations that need checking |
| Unknowns | What the data does not show |
| Confidence | High, medium or low, with the reason. It is not a probability |

RHD refuses to invent evidence. Follow-up questions such as "Who opened it?" refer to the last issue or pull request.
