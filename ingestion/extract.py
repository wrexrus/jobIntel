import json
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import requests


API_URL = "https://www.arbeitnow.com/api/job-board-api"
MAX_PAGES = 5

MAX_RETRIES = 3
BACKOFF_FACTOR = 2
REQUEST_TIMEOUT = 30

RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DATA_DIR = BASE_DIR / "data" / "raw" / "arbeitnow"


def get_retry_delay(
    attempt: int,
    retry_after: str | None,
) -> float:
    delay = BACKOFF_FACTOR * (2 ** attempt)

    if retry_after is None:
        return delay

    try:
        seconds = int(retry_after)
        return max(delay, seconds)

    except ValueError:
        try:
            retry_time = parsedate_to_datetime(retry_after)

            if retry_time.tzinfo is None:
                return delay

            remaining = (
                retry_time - datetime.now(timezone.utc)
            ).total_seconds()

            return max(delay, remaining)

        except (TypeError, ValueError, OverflowError):
            return delay


def fetch_jobs(url: str) -> dict:
    for attempt in range(MAX_RETRIES + 1):
        retry_after = None

        try:
            response = requests.get(
                url,
                timeout=REQUEST_TIMEOUT,
            )

            response.raise_for_status()

            return response.json()

        except requests.exceptions.SSLError:
            raise

        except requests.exceptions.HTTPError as error:
            status_code = error.response.status_code

            if status_code not in RETRYABLE_STATUS_CODES:
                raise

            if attempt == MAX_RETRIES:
                raise

            retry_after = error.response.headers.get(
                "Retry-After"
            )

            reason = f"HTTP {status_code}"

        except (
            requests.exceptions.Timeout,
            requests.exceptions.ConnectionError,
        ) as error:

            if attempt == MAX_RETRIES:
                raise

            reason = type(error).__name__

        delay = get_retry_delay(attempt, retry_after)

        print(
            f"{reason}. Retrying in {delay:.1f} seconds "
            f"({attempt + 1}/{MAX_RETRIES})..."
        )

        time.sleep(delay)

    raise RuntimeError("Request attempts exhausted.")


def create_run_directory() -> Path:
    timestamp = datetime.now(timezone.utc).strftime(
        "%Y%m%dT%H%M%S%fZ"
    )

    run_directory = RAW_DATA_DIR / timestamp
    run_directory.mkdir(parents=True, exist_ok=False)

    return run_directory


def save_raw_data(
    data: dict,
    run_directory: Path,
    page_number: int,
) -> Path:

    file_path = run_directory / f"page-{page_number:03d}.json"

    with file_path.open("x", encoding="utf-8") as file:
        json.dump(data, file, indent=4, ensure_ascii=False)

    return file_path


def extract_jobs() -> None:
    run_directory = create_run_directory()

    next_url = API_URL
    page_number = 1
    total_jobs = 0

    visited_urls: set[str] = set()

    while next_url is not None and page_number <= MAX_PAGES:

        if next_url in visited_urls:
            raise RuntimeError(f"Repeated pagination URL: {next_url}")

        visited_urls.add(next_url)

        print(f"Fetching page {page_number}...")

        result = fetch_jobs(next_url)

        jobs = result["data"]

        if not isinstance(jobs, list):
            raise ValueError("Expected 'data' to be a list.")

        saved_file = save_raw_data(
            result,
            run_directory,
            page_number,
        )

        total_jobs += len(jobs)

        print(f"Saved {len(jobs)} jobs to {saved_file.name}")

        next_url = result["links"]["next"]

        page_number += 1

    if next_url is not None:
        print(f"Page limit of {MAX_PAGES} reached. More pages available.")
    else:
        print("All available pages fetched.")

    print(f"Total pages fetched: {page_number - 1}")
    print(f"Total job records fetched: {total_jobs}")
    print(f"Raw data saved to: {run_directory}")


if __name__ == "__main__":
    extract_jobs()
