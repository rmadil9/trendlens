"""
Usage:
    cd backend
    .venv/bin/python scripts/ask.py "what's new in AI this week?"
"""
import sys
import logging
from datetime import datetime, timezone

from dotenv import load_dotenv

load_dotenv(dotenv_path=".env")  # must run before any module reads GEMINI_API_KEY

from src.storage.vector_store import get_client, ensure_collection
from src.generation.answerer import answer_question

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s — %(message)s")


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python scripts/ask.py \"your question here\"")
        sys.exit(1)

    question = sys.argv[1]
    print(f"\nQuestion: {question}\n{'─' * 60}")

    qdrant = get_client()
    ensure_collection(qdrant)

    answer = answer_question(question, qdrant, time_window="week")

    print(answer.text)
    if answer.sources:
        print("\nSources:")
    for i, s in enumerate(answer.sources, start=1):
        date = datetime.fromtimestamp(s["published_at"], tz=timezone.utc).strftime("%Y-%m-%d")
        print(f"[{i}] {s['source']} — {s['title']} ({date})\n    {s['url']}")
    print(f"\nAnswered by: {answer.model}")


if __name__ == "__main__":
    main()
