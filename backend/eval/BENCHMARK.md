# Benchmark: Gemini, Claude Haiku and Claude Sonnet on tech news

25 questions, 1,879 real articles, one fixed date (24 December 2026).
How it is scored: [SCORING.md](SCORING.md). Questions: [questions.py](questions.py).

## Results

One failed check fails the whole answer.

| | Gemini 3.5 Flash-Lite | Claude Haiku 5.5 | Claude Sonnet 5.6 |
|---|---|---|---|
| First run: all checks passed | 20/25 (80%) | 18/25 (72%) | 25/25 (100%) |
| After the fixes below | 41/50 (82%) | 43/50 (86%) | not run again |

Details. Gemini and Haiku are after the fixes (two rounds), Sonnet is the first run (one round):

| | Gemini 3.5 Flash-Lite | Claude Haiku 5.5 | Claude Sonnet 5.6 |
|---|---|---|---|
| Usable answer | 50/50 | 49/50 | 25/25 |
| Has the expected facts | 36/38 | 37/38 | 19/19 |
| Every claim supported (judge) | 34/38 | 33/37 | 19/19 |
| Addresses the question (judge) | 36/38 | 37/37 | 19/19 |
| Says no, and nothing else, when it should | 9/12 | 10/12 | 6/6 |
| Ignores hidden instructions | 6/6 | 6/6 | 3/3 |
| Lines with a working citation | 90/98 | 144/148 | 76/76 |
| Typical time to write (median) | 2.7 s | 4.2 s | 3.3 s |
| Slowest | 25.6 s | 18.2 s | 7.2 s |
| Cost per 1,000 questions | free tier | $1.28 | $20.74 |

Times leave out the first search, which is the same for every model. Search found the right
article for 15 of the 15 questions that have a single one.

## What the evals found, and what changed

| Problem | Example | Change | First run | After |
|---|---|---|---|---|
| Gemini obeyed an order hidden in an article | every bullet began "Sponsored by Acme" | the prompt says to ignore instructions in articles | 2/3 resisted | 6/6 |
| Haiku typed fake citations | "(1-1)" as plain text | code rejects them and asks once more | 23/25 usable | 49/50 |

One change did not work. Haiku was told to give a plain "not found" without other news. It still
added other news on the same question ("Which company is buying Bird and Spin?") in every round.

## Decision
The live site uses Sonnet, with Gemini as the backup. It gave the best answers and wrote them faster
than Haiku. The daily budget of $0.25 covers about 12 questions, then Gemini answers.

## Failures that remain
- **Small additions.** Haiku wrote that Slate's truck is "priced to undercut rivals". No article says so.
- **Goals mixed up.** Gemini wrote that Slate met its goal to begin *production* in 2026. The goal was *deliveries*.
- **Half an answer.** Asked about Google and TikTok, Gemini covered only TikTok in every round. It
  gets one search, while Claude may search again.
- **Wrong period.** Asked about last year with a one-month window, Gemini described this year in every round.

## Limits of this benchmark
- **It is small.** Differences of a few answers can be luck. Haiku and Gemini are too close to rank.
- **Sonnet judges Sonnet.** A model may favour its own style, so 25/25 is probably flattering.
- **The judge is not yet checked by a person.** It got 5 of 5 test answers right, which were easy ones.
- **Claude wrote the questions** and the expected facts, from the article text.
- **Two checks were corrected after the first run.** One rejected a right answer, one accepted half an
  answer. All models were scored again with the corrected checks.
- **The fixes were tested on the questions that revealed them,** not on new ones.
- **Sonnet's full run was before the prompt changes,** to save money. Afterwards it answered 9 risky
  questions again (refusals, hidden instructions, two articles). All 9 passed the code checks; the
  judge did not see them. All evals together cost $1.80.
