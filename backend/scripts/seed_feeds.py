"""
Ingest cron (Cron 1): polls RSS feeds and writes new articles to SQLite only.
New rows default to is_embedded=0, so src.ingestion.pipeline (Cron 2) picks
them up on its next run — this script never touches Qdrant.

Run it twice: second run should show 0 inserted, unless the first run hit the cap.

Usage (from backend/):
    python -m scripts.seed_feeds
"""
import logging
import os
import sqlite3
import sys
from collections import Counter, deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.ingestion.feeds import FEEDS, Feed
from src.ingestion.fetcher import poll_feed
from src.storage.article_store import (
    Article,
    article_exists,
    insert_article,
    last_article_id_by_source,
)
from src.storage.database import get_connection

logging.basicConfig(
    level=logging.DEBUG,                          # DEBUG so the sample entry log shows up
    format="%(levelname)s %(name)s — %(message)s",
)
logger = logging.getLogger("seed_feeds")

# Hard cap on new articles per run — every inserted article gets embedded
# by the next cron, and embedding uses API quota. Capping ingestion
# is what actually caps spend; the embed cron just drains whatever's queued.
MAX_ARTICLES_PER_RUN = int(os.getenv("MAX_ARTICLES_PER_RUN", "5"))

MAX_ENTRIES_PER_FEED = 5


def ingest(conn: sqlite3.Connection, feeds: list[Feed], cap: int) -> int:
    """Store up to `cap` new articles, one per feed per round. Returns how many.

    Taking turns stops busy feeds from using the whole cap. With more feeds than
    cap, a fixed order would still leave out the last ones every time, so the
    feed that has waited longest since its last stored article goes first.
    """
    last_ids = last_article_id_by_source(conn)
    waiting = deque(sorted(feeds, key=lambda feed: last_ids.get(feed.name, 0)))
    polled: dict[str, deque[Article]] = {}
    inserted: Counter[str] = Counter()

    while waiting and inserted.total() < cap:
        feed = waiting.popleft()
        if feed.name not in polled:  # polled on its first turn, so unused feeds cost nothing
            polled[feed.name] = deque(
                poll_feed(feed, MAX_ENTRIES_PER_FEED, is_known=lambda url: article_exists(conn, url))
            )

        articles = polled[feed.name]
        while articles:
            if insert_article(conn, articles.popleft()):  # False = duplicate, try the next
                inserted[feed.name] += 1
                break
        if articles:
            waiting.append(feed)

    for name, count in inserted.items():
        logger.info("%s → inserted: %d", name, count)
    return inserted.total()


def main():
    conn = get_connection()
    total_inserted = ingest(conn, FEEDS, MAX_ARTICLES_PER_RUN)

    logger.info("=" * 50)
    logger.info("TOTAL — inserted: %d (cap: %d/run)", total_inserted, MAX_ARTICLES_PER_RUN)

    # Quick sanity check: query the DB and print 3 rows so you can see real data
    rows = conn.execute(
        "SELECT source, title, published_at FROM articles ORDER BY ingested_at DESC LIMIT 3"
    ).fetchall()

    logger.info("Latest 3 rows in DB:")
    for row in rows:
        logger.info("  [%s] %s (%s)", row["source"], row["title"], row["published_at"])


if __name__ == "__main__":
    main()
