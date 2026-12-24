"""
Decides who answers: Claude first, Gemini when Claude cannot.

Claude is skipped when it has no key or today's budget is spent, and replaced
when a call fails. A visitor should get an answer in every one of those cases.
"""
import logging
import os
import sqlite3

import anthropic
from qdrant_client import QdrantClient

from src.generation.answer import Answer
from src.generation.claude_generator import ClaudeAnswerError, answer_with_claude
from src.generation.generator import generate_answer
from src.generation.prompt import NO_ARTICLES_MESSAGE, NO_RELEVANT_INFO_MESSAGE
from src.retrieval.retriever import retrieve
from src.retrieval.sources import dedupe_sources
from src.storage.claude_spend import add_spend, spent_today
from src.storage.database import get_connection

logger = logging.getLogger(__name__)

# The API is public, so someone else decides how many questions are asked. This
# caps what a day can cost. Replies already in progress can go slightly over it.
DAILY_BUDGET_USD = float(os.getenv("CLAUDE_DAILY_BUDGET_USD", "0.25"))


def answer_question(question: str, qdrant: QdrantClient, time_window: str) -> Answer:
    """Search the time window, then answer from what was found."""
    chunks = retrieve(question, qdrant, time_window=time_window)
    if not chunks:
        # The window holds no articles at all, so other search words cannot help.
        return Answer(text=NO_ARTICLES_MESSAGE, sources=[], model=None)

    try:
        if _claude_is_available():
            return answer_with_claude(
                question,
                chunks,
                time_window,
                search=lambda query: retrieve(query, qdrant, time_window=time_window),
                record_cost=lambda cost: add_spend(get_connection(), cost),
            )
    except (anthropic.RateLimitError, anthropic.InternalServerError, anthropic.APIConnectionError) as e:
        logger.warning("Claude is unavailable, using Gemini: %s", e)
    except ClaudeAnswerError as e:
        logger.warning("No usable answer from Claude, using Gemini: %s", e)
    except (anthropic.APIError, sqlite3.Error):
        # Ours to fix (wrong key, no credit, bad request, database), so log it loudly.
        logger.exception("Claude call failed, using Gemini")

    return _answer_with_gemini(question, chunks)


def _claude_is_available() -> bool:
    if not os.getenv("ANTHROPIC_API_KEY"):
        return False
    spent = spent_today(get_connection())
    if spent >= DAILY_BUDGET_USD:
        logger.warning("Claude budget for today is spent ($%.4f), using Gemini", spent)
        return False
    return True


def _answer_with_gemini(question: str, chunks: list[dict]) -> Answer:
    model, text = generate_answer(question, chunks)
    # No sources when nothing relevant was found: the articles were retrieved but
    # judged irrelevant, so listing them would mislead.
    sources = [] if text == NO_RELEVANT_INFO_MESSAGE else dedupe_sources(chunks)
    return Answer(text=text, sources=sources, model=model)
