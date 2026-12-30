# RHD, the Repository Health Director

RHD answers questions about one repository and suggests what to do. A person decides.

## Kinds of questions

Overview, architecture, health, priorities, full review, one issue, one pull request, pull request risks, duplicates, security reports, missing information, release checks, maintenance, weekly brief and waiting approvals. Anything else becomes a search of the repository.

How a question finds its analysis, in this order:

1. Fixed rules for clear wordings and for numbers such as "issue 9".
2. A question that names something in the repository, for example a file or a word from its titles, becomes a search.
3. The most similar of about 350 example questions, in English and Hinglish (`services/question_examples.py`).
4. A connected language model, if there is one. It may only pick from the list.
5. A guess. The answer then says that it is a guess, and suggests the nearest other questions.

[evaluation.md](evaluation.md) has the measured accuracy.

## Parts of an answer

| Part | Meaning |
| --- | --- |
| Verified facts | Taken from stored GitHub data, each with a source |
| Interpretations | What a rule concludes from facts, with the reason |
| Hypotheses | Possible explanations that need checking |
| Unknowns | What the data does not show |
| Confidence | High, medium or low, with the reason. It is not a probability |

RHD refuses to invent evidence. Follow-up questions such as "Who opened it?" refer to the last issue or pull request.
