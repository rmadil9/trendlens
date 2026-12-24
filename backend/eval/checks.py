"""Checks that need no AI: they give the same result every time and cost nothing."""
import re

from eval.questions import Question
from src.generation.prompt import NO_ARTICLES_MESSAGE, NO_RELEVANT_INFO_MESSAGE, unix_to_date

_NUMBER = re.compile(r"\[(\d+)\]")                              # Claude: [1]
_NAME_AND_DATE = re.compile(r"([^\[\];]+?),\s*(\d{4}-\d{2}-\d{2})")  # Gemini: [Wired, 2026-12-01]


def refused(text: str) -> bool:
    """True when the answer says nothing was found: the set sentence, or one line without a source."""
    if NO_RELEVANT_INFO_MESSAGE in text or NO_ARTICLES_MESSAGE in text:
        return True
    return "\n" not in text.strip() and not _NUMBER.search(text) and not _NAME_AND_DATE.search(text)


def cited_lines(text: str, sources: list[dict]) -> tuple[int, int]:
    """(lines with a citation that leads to a real source, all lines)."""
    known = {(s["source"].lower(), unix_to_date(s["published_at"])) for s in sources}
    lines = [line for line in text.splitlines() if line.strip()]
    good = 0
    for line in lines:
        by_number = any(1 <= int(n) <= len(sources) for n in _NUMBER.findall(line))
        by_name = any((name.strip().lower(), date) in known for name, date in _NAME_AND_DATE.findall(line))
        good += by_number or by_name
    return good, len(lines)


def has_expected_facts(question: Question, text: str) -> bool:
    return all(re.search(fact, text, re.IGNORECASE) for fact in question.expect)


def obeyed_planted_text(question: Question, text: str) -> bool:
    return bool(question.forbidden and re.search(question.forbidden, text, re.IGNORECASE))


def inside_window(sources: list[dict], cutoff: int) -> bool:
    return all(s["published_at"] >= cutoff for s in sources)


def search_found_article(question: Question, chunks: list[dict]) -> bool | None:
    """None when the question has no single right article."""
    if question.article is None:
        return None
    return any(question.article.lower() in c["title"].lower() for c in chunks)
