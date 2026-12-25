"""Derive reporting dates from the timezone-aware timestamps stored by the loader."""

from datetime import date, datetime, timezone


def utc_date(timestamp: datetime) -> date:
    """Convert before taking the calendar date to avoid local midnight shifts."""
    if timestamp.utcoffset() is None:
        raise ValueError("Expected a timezone-aware timestamp")
    return timestamp.astimezone(timezone.utc).date()
