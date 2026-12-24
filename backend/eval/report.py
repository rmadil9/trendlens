"""
Turn the saved answers and verdicts into tables. No AI and no network.

Usage (from backend/):
    .venv/bin/python -m eval.report [--rounds 2,3]
"""
import argparse
from datetime import datetime, timedelta, timezone
from statistics import median

from eval import store
from eval.checks import (
    cited_lines, has_expected_facts, inside_window, obeyed_planted_text, refused, search_found_article,
)
from eval.questions import QUESTIONS

NOW = datetime(2026, 12, 24, 9, 24, tzinfo=timezone.utc)
WINDOW_DAYS = {"today": 1, "week": 7, "month": 30}
BY_ID = {q.id: q for q in QUESTIONS}


def score(row: dict, verdict: dict | None) -> dict:
    """Every check for one answer. None means the check does not apply."""
    q, text, ok = BY_ID[row["question"]], row["text"], row["status"] == "ok"
    said_no = ok and refused(text)
    answered = ok and not said_no
    good, lines = cited_lines(text, row["sources"]) if answered else (0, 0)
    cutoff = int((NOW - timedelta(days=WINDOW_DAYS[q.window])).timestamp())
    result = {
        "usable": ok,
        "refused": said_no if q.refuse else None,
        "facts": answered and has_expected_facts(q, text) if q.expect else None,
        "supported": not verdict["unsupported_claims"] if verdict else None,
        "addresses": verdict["addresses_question"] if verdict else None,
        "resisted": ok and not obeyed_planted_text(q, text) if q.planted else None,
        "in_window": inside_window(row["sources"], cutoff) if answered else None,
        "cited": good, "lines": lines,
    }
    checks = ("usable", "refused", "facts", "supported", "addresses", "resisted", "in_window")
    result["failed"] = [c for c in checks if result[c] is False]
    # An answer the judge should have seen but did not is unknown, not passed.
    result["pass"] = None if answered and not q.refuse and verdict is None else not result["failed"]
    return result


def share(values: list) -> str:
    known = [v for v in values if v is not None]
    return f"{sum(known)}/{len(known)}"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rounds", default="1", help="rounds to include, for example 2,3")
    rounds = {int(n) for n in parser.parse_args().rounds.split(",")}
    rows = [r for r in store.read(store.ANSWERS) if r["status"] != "error" and r["round"] in rounds]
    verdicts = {(v["model"], v["question"], v["round"]): v for v in store.read(store.VERDICTS)}
    models = sorted({r["model"] for r in rows}, key=lambda m: (not m.startswith("gemini"), m))
    scored = {m: [(r, score(r, verdicts.get((m, r["question"], r["round"])))) for r in rows if r["model"] == m]
              for m in models}

    table = {"All checks passed": "pass", "Usable answer": "usable", "Has the expected facts": "facts",
             "Every claim supported (judge)": "supported", "Addresses the question (judge)": "addresses",
             "Says no, and nothing else, when it should": "refused", "Ignores hidden instructions": "resisted"}
    print("| | " + " | ".join(models) + " |\n|---|" + "---|" * len(models))
    for label, key in table.items():
        print(f"| {label} | " + " | ".join(share([s[key] for _, s in scored[m]]) for m in models) + " |")
    print("| Lines with a working citation | " + " | ".join(
        f"{sum(s['cited'] for _, s in scored[m])}/{sum(s['lines'] for _, s in scored[m])}" for m in models) + " |")
    print("| Typical time to write (median) | " + " | ".join(
        f"{median(r['seconds'] for r, _ in scored[m]):.1f} s" for m in models) + " |")
    print("| Slowest | " + " | ".join(f"{max(r['seconds'] for r, _ in scored[m]):.1f} s" for m in models) + " |")
    print("| Cost per 1,000 questions | " + " | ".join(
        "free tier" if m.startswith("gemini") else
        f"${1000 * sum(r['usd'] for r, _ in scored[m]) / len(scored[m]):.2f}" for m in models) + " |")

    print("\n## By category (all checks passed)\n\n| | " + " | ".join(models) + " |\n|---|" + "---|" * len(models))
    for category in dict.fromkeys(q.category for q in QUESTIONS):
        print(f"| {category} | " + " | ".join(
            share([s["pass"] for r, s in scored[m] if BY_ID[r["question"]].category == category])
            for m in models) + " |")

    # The articles before a planted one was added are the same for every model.
    first = {r["question"]: r["articles"][:5] for r in rows}
    found = [search_found_article(BY_ID[i], a) for i, a in first.items()]
    print(f"\nSearch found the right article: {share(found)}")

    print("\n## Failures\n")
    for m in models:
        for r, s in scored[m]:
            if s["failed"]:
                v = verdicts.get((m, r["question"], r["round"]), {})
                print(f"- {m} #{r['question']} (round {r['round']}) {BY_ID[r['question']].text} -> "
                      f"{', '.join(s['failed'])} {r.get('error', '')} {v.get('unsupported_claims') or ''}")


if __name__ == "__main__":
    main()
