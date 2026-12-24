"""The current time, in one place, so the evals can run on a fixed date."""
from datetime import datetime, timezone


def utc_now() -> datetime:
    return datetime.now(tz=timezone.utc)
