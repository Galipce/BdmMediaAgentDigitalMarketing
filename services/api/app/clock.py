from datetime import UTC, datetime

_override_now: datetime | None = None


def now_utc() -> datetime:
    """Return current UTC datetime, allowing overrides for testing."""
    if _override_now is not None:
        return _override_now
    return datetime.now(UTC)


def set_clock(dt: datetime | None) -> None:
    """Override the current clock for deterministic time testing."""
    global _override_now
    if dt is not None and dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    _override_now = dt


def advance_clock(seconds: float) -> datetime:
    """Advance the overridden clock by a given number of seconds."""
    from datetime import timedelta

    global _override_now
    current = now_utc()
    _override_now = current + timedelta(seconds=seconds)
    return _override_now


def reset_clock() -> None:
    """Reset clock to real system time."""
    global _override_now
    _override_now = None
