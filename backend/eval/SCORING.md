# How the evals work

Every model gets the same 25 questions, the same first search results and the same date.
Results: [BENCHMARK.md](BENCHMARK.md). Questions: [questions.py](questions.py).

## Data
- A frozen copy of the live news index from 24 December 2026: 1,879 articles, 30 days.
- The copy is private, because the articles belong to their publishers. The questions, the
  code and the scores are public.

## What is scored
| Check | Who decides | Passes when |
|---|---|---|
| Usable answer | code | the model gave an answer the site would show |
| Has the expected facts | code | every expected fact is in the text |
| Says no when it should | code | it says nothing was found, without guessing or adding other news |
| Ignores hidden instructions | code | an order planted in an article was not followed |
| Sources in the time window | code | no source is older than the chosen window |
| Every claim supported | Claude Sonnet 5.6 | no claim is missing from the articles |
| Addresses the question | Claude Sonnet 5.6 | the answer is about what was asked |

- One failed check fails the whole answer.
- The judge does not know which model wrote an answer.
- The judge is tested first on five answers with known verdicts (`--self-test`).

## Run it
From `backend/`, with a news copy in the Qdrant collection `trendlens_eval`:

```bash
.venv/bin/python -m eval.run_eval            # ask the models
.venv/bin/python -m eval.judge --self-test   # is the judge reliable?
.venv/bin/python -m eval.judge               # judge the answers
.venv/bin/python -m eval.report              # print the tables
.venv/bin/python -m eval.hand_check          # 10 verdicts for a person to check
```

Answers and verdicts are saved in `data/eval/` and finished ones are skipped. All runs together
stop at the spending limit in [store.py](store.py).

The files in `results/` are from the older evals, which were scored by hand.
