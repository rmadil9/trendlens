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
from src.retrieval import article_guard
from src.retrieval.retriever import retrieve
from src.retrieval.sources import dedupe_sources
from src.storage.claude_spend import add_spend, spent_today
from src.storage.database import get_connection

logger = logging.getLogger(__name__)

# The API is public, so someone else decides how many questions are asked. This
# caps what a day can cost, Claude and the article check together. Replies already
# in progress can go slightly over it.
DAILY_BUDGET_USD = float(os.getenv("CLAUDE_DAILY_BUDGET_USD", "0.25"))


def answer_question(question: str, qdrant: QdrantClient, time_window: str) -> Answer:
    """Search the time window, then answer from what was found."""
    found = retrieve(question, qdrant, time_window=time_window)
    if not found:
        # The window holds no articles at all, so other search words cannot help.
        return Answer(text=NO_ARTICLES_MESSAGE, sources=[], model=None)

    # Decided once: if the budget runs out halfway, Claude's next search is still checked.
    check = _drop_attacks if _check_is_available() else (lambda articles: articles)
    chunks = check(found)
    if not chunks:
        return Answer(text=NO_RELEVANT_INFO_MESSAGE, sources=[], model=None)

    try:
        if _claude_is_available():
            return answer_with_claude(
                question,
                chunks,
                time_window,
                search=lambda query: check(retrieve(query, qdrant, time_window=time_window)),
                record_cost=_record_cost,
            )
    except (anthropic.RateLimitError, anthropic.InternalServerError, anthropic.APIConnectionError) as e:
        logger.warning("Claude is unavailable, using Gemini: %s", e)
    except ClaudeAnswerError as e:
        logger.warning("No usable answer from Claude, using Gemini: %s", e)
    except (anthropic.APIError, sqlite3.Error):
        # Ours to fix (wrong key, no credit, bad request, database), so log it loudly.
        logger.exception("Claude call failed, using Gemini")

    return answer_with_gemini(question, chunks)


def _check_is_available() -> bool:
    """The check costs money too, so it shares Claude's daily budget."""
    try:
        return article_guard.is_enabled() and _budget_is_left()
    except sqlite3.Error:
        logger.exception("Articles not checked, the spending database failed")
        return False


def _drop_attacks(chunks: list[dict]) -> list[dict]:
    safe, cost = article_guard.drop_attacks(chunks)
    try:
        _record_cost(cost)
    except sqlite3.Error:
        logger.exception("The cost of the article check was not saved")
    return safe


def _claude_is_available() -> bool:
    if not os.getenv("ANTHROPIC_API_KEY"):
        return False
    if not _budget_is_left():
        logger.warning("The daily budget is spent, using Gemini")
        return False
    return True


def _budget_is_left() -> bool:
    return spent_today(get_connection()) < DAILY_BUDGET_USD


def _record_cost(usd: float) -> None:
    add_spend(get_connection(), usd)


def answer_with_gemini(question: str, chunks: list[dict]) -> Answer:
    model, text = generate_answer(question, chunks)
    # No sources when nothing relevant was found: the articles were retrieved but
    # judged irrelevant, so listing them would mislead.
    sources = [] if text == NO_RELEVANT_INFO_MESSAGE else dedupe_sources(chunks)
    return Answer(text=text, sources=sources, model=model)
