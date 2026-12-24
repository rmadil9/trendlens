import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass
class Article:
    url: str
    title: str
    source: str
    published_at: str   # ISO-8601
    raw_text: str
    id: int = 0
    ingested_at: str = ""


def insert_article(conn: sqlite3.Connection, article: Article) -> bool:
    """Insert article. Returns True if inserted, False if duplicate (silently skipped)."""
    try:
        conn.execute(
            """
            INSERT INTO articles (url, title, source, published_at, raw_text)
            VALUES (?, ?, ?, ?, ?)
            """,
            (article.url, article.title, article.source,
             article.published_at, article.raw_text),
        )
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        # UNIQUE constraint on url fired — this is expected for dupes
        return False


def article_exists(conn: sqlite3.Connection, url: str) -> bool:
    """Check if article already stored by URL."""
    row = conn.execute(
        "SELECT 1 FROM articles WHERE url = ? LIMIT 1",
        (url,),
    ).fetchone()
    return row is not None


def last_article_id_by_source(conn: sqlite3.Connection) -> dict[str, int]:
    """Newest row id per source — a higher id means the source was stored more recently."""
    rows = conn.execute("SELECT source, MAX(id) AS last_id FROM articles GROUP BY source")
    return {row["source"]: row["last_id"] for row in rows}


def get_articles_since(conn: sqlite3.Connection, since: datetime) -> list[sqlite3.Row]:
    """Fetch articles published after `since`. Used by the retrieval layer."""
    return conn.execute(
        "SELECT * FROM articles WHERE published_at >= ? ORDER BY published_at DESC",
        (since.isoformat(),),
    ).fetchall()


def get_unembedded_articles(
    conn: sqlite3.Connection, since: datetime | None = None
) -> list[sqlite3.Row]:
    """Fetch articles not yet embedded into Qdrant — the embed cron's work queue.

    Newest first. With `since`, older articles are left out of the queue.
    """
    return conn.execute(
        "SELECT id, url, title, source, published_at, raw_text "
        "FROM articles WHERE is_embedded = 0 AND published_at >= ? "
        "ORDER BY published_at DESC",
        (_to_stored_format(since) if since else "",),   # every date sorts after ""
    ).fetchall()


def mark_for_reembedding(conn: sqlite3.Connection, since: datetime) -> int:
    """Put articles published after `since` back on the embed queue.

    Needed after changing the embedding model. Returns how many were reset.
    """
    cursor = conn.execute(
        "UPDATE articles SET is_embedded = 0 WHERE is_embedded = 1 AND published_at >= ?",
        (_to_stored_format(since),),
    )
    conn.commit()
    return cursor.rowcount


def _to_stored_format(moment: datetime) -> str:
    # published_at is text, so comparisons only work in the exact format the
    # fetcher writes (UTC, trailing Z). `moment` must be timezone-aware.
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def mark_embedded(conn: sqlite3.Connection, article_id: int) -> None:
    """Flip is_embedded to 1 after a successful Qdrant upsert.

    Commits immediately (per-article, not batched) so a crash partway through
    a run leaves already-embedded articles marked done — only the remainder
    gets retried on the next cron run.
    """
    conn.execute("UPDATE articles SET is_embedded = 1 WHERE id = ?", (article_id,))
    conn.commit()
