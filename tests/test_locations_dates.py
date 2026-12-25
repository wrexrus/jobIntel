from datetime import date, datetime

import pytest

from processing.dates import utc_date
from processing.locations import standardize_location


@pytest.mark.parametrize("source, expected", [
    (None, None), (" \t ", None), ("N/A", None), ("unknown", None),
    (" london ,UK ", "London"), ("UK – London", "London"),
    ("Berlin, Germany", "Berlin"), ("München", "Munich"),
    ("Zurich, Zürich, Switzerland", "Zürich"), ("Zu\u0308rich", "Zürich"),
    ("Homeoffice", "Remote"), ("REMOTE JOB", "Remote"),
    ("Deutschland", "Germany"), ("Nederland", "Netherlands"),
    ("London, NYC", "London, NYC"), ("Berlin, Hybrid", "Berlin, Hybrid"),
    ("Remote-Germany", "Remote-Germany"), ("Paris, Texas", "Paris, Texas"),
    ("  Stetten  am kalten Markt ", "Stetten am kalten Markt"),
])
def test_location_label(source, expected):
    assert standardize_location(source) == expected
    assert standardize_location(expected) == expected


@pytest.mark.parametrize("source, expected", [
    ("2026-12-24T00:00:00Z", date(2026, 12, 24)),
    ("2026-01-01T02:00:00+05:30", date(2025, 12, 31)),
    ("2024-02-28T23:30:00-05:00", date(2024, 2, 29)),
])
def test_calendar_day_in_utc(source, expected):
    assert utc_date(datetime.fromisoformat(source)) == expected


def test_reject_ambiguous_local_time():
    with pytest.raises(ValueError, match="timezone-aware"):
        utc_date(datetime(2026, 12, 24))
