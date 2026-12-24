"""Fetch a fresh Arbeitnow snapshot and persist pending runs."""

import logging

from database.load import load_runs
from ingestion.extract import extract_jobs, setup_logging


def main() -> int:
    setup_logging()
    try:
        extract_jobs()
    except Exception:
        logging.exception("Extraction failed. Loading skipped.")
        return 1

    try:
        return load_runs(commit=True)
    except Exception:
        logging.exception("Loading stopped. Check pending snapshots before retrying.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
