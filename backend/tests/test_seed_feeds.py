"""
Unit tests for how new articles are shared out between feeds.
Run: cd backend && .venv/bin/python -m pytest tests/test_seed_feeds.py -v
"""
import pytest

from scripts import seed_feeds
from src.ingestion.feeds import Feed
from tests.conftest import make_article

FEEDS = [Feed(name, f"https://{name}.example.com/rss") for name in ("a", "b", "c")]


@pytest.fixture()
def feed_entries(monkeypatch):
    """Fake feeds: maps a feed name to its entry numbers. Edit it inside a test."""
    entries = {}

    def fake_poll(feed, max_articles, is_known):
        urls = [f"https://{feed.name}.example.com/{n}" for n in entries.get(feed.name, [])]
        return [make_article(url=u, source=feed.name) for u in urls if not is_known(u)]

    monkeypatch.setattr(seed_feeds, "poll_feed", fake_poll)
    return entries


def _stored_sources(conn):
    return [row["source"] for row in conn.execute("SELECT source FROM articles ORDER BY id")]


def test_feeds_take_turns(in_memory_db, feed_entries):
    feed_entries.update(a=[1, 2, 3], b=[1, 2, 3], c=[1, 2, 3])

    assert seed_feeds.ingest(in_memory_db, FEEDS, cap=5) == 5
    assert _stored_sources(in_memory_db) == ["a", "b", "c", "a", "b"]


def test_feed_left_out_by_the_cap_goes_first_next_time(in_memory_db, feed_entries):
    feed_entries.update(a=[1, 2, 3], b=[1, 2, 3], c=[1, 2, 3])

    seed_feeds.ingest(in_memory_db, FEEDS, cap=2)
    seed_feeds.ingest(in_memory_db, FEEDS, cap=2)

    assert _stored_sources(in_memory_db) == ["a", "b", "c", "a"]


def test_quiet_feeds_leave_their_share_to_others(in_memory_db, feed_entries):
    feed_entries.update(b=[1, 2, 3, 4])

    assert seed_feeds.ingest(in_memory_db, FEEDS, cap=3) == 3
    assert _stored_sources(in_memory_db) == ["b", "b", "b"]


def test_second_run_stores_nothing_new(in_memory_db, feed_entries):
    feed_entries.update(a=[1], b=[1])

    assert seed_feeds.ingest(in_memory_db, FEEDS, cap=5) == 2
    assert seed_feeds.ingest(in_memory_db, FEEDS, cap=5) == 0
