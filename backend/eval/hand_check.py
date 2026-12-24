"""
Write a sheet for a person to check the judge: 10 judged answers, with the
judge's verdicts at the end so they do not influence the reader.

Usage (from backend/):
    .venv/bin/python -m eval.hand_check
"""
import random
import re

from eval import store
from eval.questions import QUESTIONS

SHEET = store.DATA_DIR / "hand_check.md"


def main() -> None:
    questions = {q.id: q for q in QUESTIONS}
    answers = {(r["model"], r["question"], r["round"]): r for r in store.read(store.ANSWERS)}
    verdicts = store.read(store.VERDICTS)
    pick = random.Random(1)  # the same sheet every time
    failed = [v for v in verdicts if v["unsupported_claims"] or not v["addresses_question"]]
    passed = [v for v in verdicts if v not in failed]
    chosen = pick.sample(failed, min(5, len(failed))) + pick.sample(passed, 5)
    pick.shuffle(chosen)

    sheet = ["# Check the judge\n\nFor each answer: is every claim in the articles below it? Write yes or no, "
             "then compare with the list at the end.\n"]
    key = ["\n# The judge's verdicts\n"]
    for i, v in enumerate(chosen, start=1):
        row = answers[(v["model"], v["question"], v["round"])]
        cited = {s["url"] for s in row["sources"]}
        passages = {a["text"]: a for a in row["articles"] if a["url"] in cited}.values()
        sheet.append(f"\n## {i}. {questions[v['question']].text}\n\n{row['text']}\n\nAll claims supported: ____\n")
        sheet += [f"\n<details><summary>{a['source']}: {a['title']}</summary>\n\n{re.sub(r'\s*\n\s*', chr(10), a['text'])}\n\n</details>\n"
                  for a in passages]
        problems = "; ".join(v["unsupported_claims"]) or "none"
        key.append(f"{i}. Unsupported claims: {problems}. {v['reason']}\n")
    SHEET.write_text("\n".join(sheet + key))
    print(f"Wrote {SHEET}")


if __name__ == "__main__":
    main()
