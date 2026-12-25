"""Fetch Arbeitnow jobs, load pending runs and refresh processed tables."""

import logging

from database.load import load_runs
from database.process import run_processing
from ingestion.extract import extract_jobs, setup_logging


def main() -> int:
    setup_logging()
    try:
        extract_jobs()
    except Exception:
        logging.exception("Extraction failed. Loading skipped.")
        return 1

    try:
        status = load_runs(commit=True)
    except Exception:
        logging.exception("Loading stopped. Check pending snapshots before retrying.")
        return 1

    if status:
        logging.error("Ingestion needs attention. Processing skipped.")
        return status

    try:
        logging.info("Refreshing processed jobs and skill links.")
        run_processing(commit=True)
    except Exception:
        logging.exception(
            "Processing failed after ingestion. Retry with python -m database.process --commit"
        )
        return 1

    logging.info("Pipeline complete. Processed tables verified and committed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
