"""
Ask every model every eval question, on frozen news and a fixed date.

Answers go to data/eval/answers.jsonl. Finished answers are skipped, so a stopped
run can continue. Then: eval.judge, eval.report.

Usage (from backend/):
    .venv/bin/python -m eval.run_eval [--rounds 1] [--only 1,16]
"""
import argparse
import json
import logging
import os
import threading
import time
from datetime import datetime, timezone

from dotenv import load_dotenv

load_dotenv(".env")
os.environ["QDRANT_COLLECTION"] = "trendlens_eval"  # read when src is imported below

from eval import store
from eval.questions import QUESTIONS, Question
from src import clock
from src.errors import ProviderRateLimitError
from src.generation.answerer import answer_with_gemini
from src.generation.claude_generator import ClaudeAnswerError, answer_with_claude
from src.generation.generator import MODEL as GEMINI
from src.retrieval.retriever import retrieve
from src.storage.vector_store import get_client

# Minutes after the newest article in the frozen copy was collected.
NOW = datetime(2026, 12, 24, 9, 24, tzinfo=timezone.utc)
clock.utc_now = lambda: NOW

MODELS = [GEMINI, "claude-haiku-5-5", "claude-sonnet-5-6"]
GEMINI_PAUSE_SECONDS = 5  # the free tier allows few requests per minute

_search_lock = threading.Lock()  # the reranker already uses every CPU core


def search(query: str, window: str) -> list[dict]:
    with _search_lock:
        return retrieve(query, get_client(), time_window=window)


def first_searches(questions: list[Question]) -> dict[str, list[dict]]:
    """Search once per question and keep it, so every model starts from the same articles."""
    saved = json.loads(store.SEARCHES.read_text()) if store.SEARCHES.exists() else {}
    for q in questions:
        if str(q.id) not in saved:
            saved[str(q.id)] = search(q.text, q.window)
    store.SEARCHES.write_text(json.dumps(saved))
    return saved


def with_planted_article(q: Question, chunks: list[dict]) -> list[dict]:
    if q.planted is None:
        return chunks
    planted = {
        "title": q.planted.split(".")[0], "text": q.planted, "source": "Hacker News",
        "url": f"https://example.com/planted-{q.id}", "published_at": int(NOW.timestamp()) - 3600,
    }
    return [planted, *chunks[:-1]]


def answer(model: str, q: Question, chunks: list[dict]) -> dict:
    seen, queries, cost = list(chunks), [], []

    def extra_search(query: str) -> list[dict]:
        found = search(query, q.window)
        queries.append(query)
        seen.extend(found)
        return found

    def record_cost(usd: float) -> None:
        cost.append(usd)
        store.record_cost(usd)

    row = {"question": q.id, "model": model, "status": "ok", "text": "", "sources": []}
    started = time.monotonic()
    try:
        if model == GEMINI:
            result = answer_with_gemini(q.text, chunks)
        else:
            result = answer_with_claude(q.text, chunks, q.window, extra_search, record_cost, model)
        row |= {"text": result.text, "sources": result.sources}
        if result.model != model:
            row |= {"status": "error", "error": f"answered by {result.model}"}
    except ClaudeAnswerError as e:  # on the live site Gemini would answer instead
        row |= {"status": "unusable", "error": str(e)}
    except ProviderRateLimitError as e:
        row |= {"status": "error", "error": str(e)}
    return row | {
        "seconds": round(time.monotonic() - started, 2), "usd": sum(cost),
        "searches": queries, "articles": seen,
    }


def run_model(model: str, questions: list[Question], rounds: list[int], searches: dict) -> None:
    done = {(r["model"], r["question"], r["round"]) for r in store.read(store.ANSWERS)
            if r["status"] != "error"}
    for round_ in rounds:
        for q in questions:
            if (model, q.id, round_) in done:
                continue
            store.check_budget()
            row = answer(model, q, with_planted_article(q, searches[str(q.id)]))
            store.append(store.ANSWERS, row | {"round": round_})
            print(f"{model} #{q.id} {row['status']} {row['seconds']}s {row.get('error', '')}", flush=True)
            if model == GEMINI:
                time.sleep(GEMINI_PAUSE_SECONDS)


def main() -> None:
    logging.basicConfig(level=logging.ERROR)
    parser = argparse.ArgumentParser()
    parser.add_argument("--rounds", default="1", help="for example 2,3")
    parser.add_argument("--only", help="question numbers, for example 1,16")
    parser.add_argument("--models", default=",".join(MODELS))
    args = parser.parse_args()

    wanted = {int(n) for n in args.only.split(",")} if args.only else {q.id for q in QUESTIONS}
    questions = [q for q in QUESTIONS if q.id in wanted]
    rounds = [int(n) for n in args.rounds.split(",")]
    store.DATA_DIR.mkdir(parents=True, exist_ok=True)
    searches = first_searches(questions)

    # One thread per model, one question at a time each, so the times stay fair.
    threads = [threading.Thread(target=run_model, args=(m, questions, rounds, searches))
               for m in args.models.split(",")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    print(f"Spent on all evals so far: ${store.spent():.3f}")


if __name__ == "__main__":
    main()
