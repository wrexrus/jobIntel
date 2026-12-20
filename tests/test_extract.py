import pytest

from ingestion.extract import get_retry_delay


@pytest.mark.parametrize(
    "attempt, retry_after, expected_delay",
    [
        (0, None, 2),
        (1, None, 4),
        (2, None, 8),
        (0, "60", 60),
        (1, "2", 4),
        (0, "invalid", 2),
    ],
)
def test_retry_delay(attempt, retry_after, expected_delay):
    assert get_retry_delay(attempt, retry_after) == expected_delay
