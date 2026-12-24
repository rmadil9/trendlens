"""Private eval files: article text belongs to the publishers, so nothing here is in git."""
import json
import threading
from pathlib import Path

DATA_DIR = Path(__file__).parent.parent / "data" / "eval"
ANSWERS = DATA_DIR / "answers.jsonl"
VERDICTS = DATA_DIR / "verdicts.jsonl"
SEARCHES = DATA_DIR / "searches.json"
_SPEND = DATA_DIR / "spend.json"

# For every eval run together, not for each run.
SPEND_LIMIT_USD = 1.80

_lock = threading.RLock()


class SpendLimitReached(Exception):
    pass


def spent() -> float:
    with _lock:  # never read the file while another thread is writing it
        return json.loads(_SPEND.read_text())["usd"] if _SPEND.exists() else 0.0


def check_budget() -> None:
    if spent() >= SPEND_LIMIT_USD:
        raise SpendLimitReached(f"${spent():.2f} of ${SPEND_LIMIT_USD:.2f} is spent")


def record_cost(usd: float) -> None:
    with _lock:
        _SPEND.write_text(json.dumps({"usd": spent() + usd}))


def append(path: Path, row: dict) -> None:
    with _lock, path.open("a") as file:
        file.write(json.dumps(row) + "\n")


def read(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
