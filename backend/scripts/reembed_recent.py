"""
Put recent articles back on the embed queue — run once after changing the
embedding model, because the new Qdrant collection starts empty while SQLite
still says those articles are embedded.

Only flips the is_embedded flag. Back up the database first, then run the embed
pipeline (or wait for its cron).

Usage (from backend/):
    python -m scripts.reembed_recent
"""
import logging
from datetime import datetime, timedelta, timezone

from src.ingestion.pipeline import EMBED_MAX_AGE_DAYS
from src.storage.article_store import mark_for_reembedding
from src.storage.database import get_connection

logger = logging.getLogger("reembed_recent")


def main() -> None:
    since = datetime.now(tz=timezone.utc) - timedelta(days=EMBED_MAX_AGE_DAYS)
    count = mark_for_reembedding(get_connection(), since)
    logger.info(
        "Marked %d articles from the last %d days for re-embedding", count, EMBED_MAX_AGE_DAYS
    )


if __name__ == "__main__":
    main()
