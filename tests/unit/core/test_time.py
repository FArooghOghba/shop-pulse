"""Unit tests for the injectable UTC clock helper."""

from datetime import UTC, datetime, timedelta, timezone

from shop_pulse.core.time import utcnow


def test_utcnow_returns_timezone_aware_utc() -> None:
    """``utcnow`` returns the current time as timezone-aware UTC."""
    # Given
    before = datetime.now(UTC)

    # When
    current = utcnow()

    # Then
    after = datetime.now(UTC)
    assert current.tzinfo is not None
    assert current.utcoffset() == timedelta(0)
    assert before <= current <= after


def test_utcnow_accepts_injected_clock() -> None:
    """An injected clock controls the timestamp returned by ``utcnow``."""
    # Given
    fixed = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)

    # When
    current = utcnow(lambda: fixed)

    # Then
    assert current == fixed
    assert current.utcoffset() == timedelta(0)


def test_utcnow_normalizes_injected_non_utc_clock_to_utc() -> None:
    """An injected non-UTC aware clock is normalized to UTC."""
    # Given
    offset = timezone(timedelta(hours=3, minutes=30))
    fixed = datetime(2026, 12, 30, 15, 30, tzinfo=offset)

    # When
    current = utcnow(lambda: fixed)

    # Then
    assert current == datetime(2026, 12, 30, 12, 0, tzinfo=UTC)
    assert current.utcoffset() == timedelta(0)
