"""UTC clock boundary for source-assigned timestamps."""

from collections.abc import Callable
from datetime import UTC, datetime

type Clock = Callable[[], datetime]


def utcnow(clock: Clock | None = None) -> datetime:
    """Return the current time as a timezone-aware UTC datetime.

    Tests and services may inject ``clock``; its return value must be
    timezone-aware and is normalized to UTC.
    """
    current = datetime.now(UTC) if clock is None else clock()
    if current.tzinfo is None or current.utcoffset() is None:
        raise ValueError("clock must return a timezone-aware datetime")
    return current.astimezone(UTC)
