"""
Unit tests for the MCP tools, called through a real in-memory MCP client.
Search and Qdrant are faked, so no key, quota or service is needed.
Run: cd backend && .venv/bin/python -m pytest tests/test_mcp_server.py -v
"""
from types import SimpleNamespace

import pytest
from mcp import Client

from src.errors import ProviderRateLimitError
from src.mcp_server import server

CHUNK = {
    "text": "Chip supply is tight.",
    "title": "Chip News",
    "source": "Wired",
    "url": "https://example.com/chips",
    "published_at": 1719446400,
    "chunk_index": 0,
}

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def searches(monkeypatch):
    """Fake search returning CHUNK; gives the list of calls made."""
    calls = []

    def fake_retrieve(question, client, **options):
        calls.append({"question": question, **options})
        return [dict(CHUNK)]

    monkeypatch.setattr(server, "retrieve", fake_retrieve)
    monkeypatch.setattr(server, "get_client", lambda: None)
    return calls


def _fake_qdrant(monkeypatch, pages):
    """Fake Qdrant whose scroll() returns `pages` one after another."""
    remaining = list(pages)

    def scroll(collection, **kwargs):
        page = remaining.pop(0)
        next_offset = "more" if remaining else None
        return [SimpleNamespace(payload=payload) for payload in page], next_offset

    monkeypatch.setattr(server, "get_client", lambda: SimpleNamespace(scroll=scroll))


async def _call(tool, **arguments):
    async with Client(server.mcp) as client:
        return await client.call_tool(tool, arguments)


async def test_every_tool_is_marked_read_only():
    async with Client(server.mcp) as client:
        tools = (await client.list_tools()).tools

    assert {tool.name for tool in tools} == {"search_news", "get_article", "list_sources"}
    assert all(tool.annotations.read_only_hint for tool in tools)


async def test_search_returns_passages_with_source_and_date(searches):
    result = await _call("search_news", query="chips", time_window="month", source="Wired", limit=3)

    assert not result.is_error
    passage = result.structured_content["results"][0]
    assert passage["url"] == CHUNK["url"]
    assert passage["published_at"] == "2024-06-27T00:00:00Z"
    assert searches == [{"question": "chips", "time_window": "month", "k": 3, "source": "Wired"}]


async def test_long_passages_are_shortened(searches, monkeypatch):
    monkeypatch.setattr(server, "retrieve", lambda *a, **k: [{**CHUNK, "text": "word " * 1000}])

    result = await _call("search_news", query="chips")

    assert len(result.structured_content["results"][0]["text"]) <= server.PASSAGE_CHARS


@pytest.mark.parametrize("arguments", [
    {"query": ""},
    {"query": "x" * 1001},
    {"query": "chips", "time_window": "year"},
    {"query": "chips", "limit": 50},
    {"query": "chips", "source": "Unknown Times"},
])
async def test_bad_input_is_refused_before_searching(searches, arguments):
    result = await _call("search_news", **arguments)

    assert result.is_error
    assert searches == []


async def test_search_limit_is_explained(searches, monkeypatch):
    def refuse(*args, **kwargs):
        raise ProviderRateLimitError("quota details")

    monkeypatch.setattr(server, "retrieve", refuse)

    result = await _call("search_news", query="chips")

    assert result.is_error
    assert "Try again" in result.content[0].text
    assert "quota details" not in result.content[0].text


async def test_get_article_returns_an_excerpt(monkeypatch):
    _fake_qdrant(monkeypatch, [[{**CHUNK, "text": "word " * 1000}]])

    result = await _call("get_article", url=CHUNK["url"])

    assert result.structured_content["title"] == "Chip News"
    assert len(result.structured_content["excerpt"]) <= server.EXCERPT_CHARS


async def test_get_article_reports_an_unknown_url(monkeypatch):
    _fake_qdrant(monkeypatch, [[]])

    result = await _call("get_article", url="https://example.com/nope")

    assert result.is_error
    assert "not found" in result.content[0].text


async def test_list_sources_counts_across_pages(monkeypatch):
    newer = {**CHUNK, "published_at": CHUNK["published_at"] + 86400}
    _fake_qdrant(monkeypatch, [[CHUNK, newer], [CHUNK, {**CHUNK, "source": "Dropped Feed"}]])

    result = await _call("list_sources")

    sources = {s["name"]: s for s in result.structured_content["sources"]}
    assert set(sources) == set(server.SOURCE_NAMES)
    assert sources["Wired"]["articles_last_30_days"] == 3
    assert sources["Wired"]["latest_article_at"] == "2024-06-28T00:00:00Z"
    assert sources["TechCrunch"]["latest_article_at"] is None
