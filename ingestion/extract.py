import json
import logging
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
LOG_DIR = BASE_DIR / "logs"
LOG_FILE = LOG_DIR / "extraction.log"

logger = logging.getLogger(__name__)


def setup_logging() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    formatter = logging.Formatter(
        fmt="%(asctime)s UTC | %(levelname)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    formatter.converter = time.gmtime

    console_handler = logging.StreamHandler()

    file_handler = logging.FileHandler(
        LOG_FILE,
        mode="a",
        encoding="utf-8",
    )

    console_handler.setFormatter(formatter)
    file_handler.setFormatter(formatter)

    logging.basicConfig(
        level=logging.INFO,
        handlers=[console_handler, file_handler],
    )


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

        logger.warning(
            "%s. Retrying in %.1f seconds (%d/%d)",
            reason,
            delay,
            attempt + 1,
            MAX_RETRIES,
        )

        time.sleep(delay)

    raise RuntimeError("Request attempts exhausted.")


def create_run_directory(*, prefix: str = "") -> Path:
    timestamp = datetime.now(timezone.utc).strftime(
        "%Y%m%dT%H%M%S%fZ"
    )

    run_directory = RAW_DATA_DIR / (prefix + timestamp)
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
    start_time = time.perf_counter()

    # A killed or timed-out attempt must never publish half a snapshot.
    run_directory = create_run_directory(prefix=".partial-")
    final_directory = RAW_DATA_DIR / run_directory.name.removeprefix(".partial-")

    logger.info("Extraction started")
    logger.info("Run ID: %s", final_directory.name)
    logger.info("Maximum pages: %d", MAX_PAGES)

    next_url = API_URL
    page_number = 1
    total_jobs = 0

    visited_urls: set[str] = set()

    while next_url is not None and page_number <= MAX_PAGES:

        if next_url in visited_urls:
            raise RuntimeError(f"Repeated pagination URL: {next_url}")

        visited_urls.add(next_url)

        logger.info("Fetching page %d", page_number)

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

        logger.info(
            "Saved %d jobs to %s",
            len(jobs),
            saved_file.name,
        )

        next_url = result["links"]["next"]

        page_number += 1

    if next_url is not None:
        logger.info(
            "Page limit of %d reached. More pages available.",
            MAX_PAGES,
        )
    else:
        logger.info("All available pages fetched.")

    run_directory.rename(final_directory)
    duration = time.perf_counter() - start_time

    logger.info("Extraction completed")
    logger.info("Total pages fetched: %d", page_number - 1)
    logger.info("Total job records fetched: %d", total_jobs)
    logger.info("Raw data saved to: %s", final_directory)
    logger.info("Extraction duration: %.2f seconds", duration)


if __name__ == "__main__":
    setup_logging()

    try:
        extract_jobs()

    except Exception:
        logger.exception("Extraction failed.")
        raise SystemExit(1)
