"""What Claude has cost per day (UTC), so spending can be capped."""
import sqlite3
from datetime import datetime, timezone


def add_spend(conn: sqlite3.Connection, cost_usd: float) -> None:
    conn.execute(
        "INSERT INTO claude_spend (day, cost_usd) VALUES (?, ?) "
        "ON CONFLICT (day) DO UPDATE SET cost_usd = cost_usd + excluded.cost_usd",
        (_today(), cost_usd),
    )
    conn.commit()


def spent_today(conn: sqlite3.Connection) -> float:
    row = conn.execute("SELECT cost_usd FROM claude_spend WHERE day = ?", (_today(),)).fetchone()
    return row["cost_usd"] if row else 0.0


def _today() -> str:
    return datetime.now(tz=timezone.utc).strftime("%Y-%m-%d")
