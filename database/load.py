"""Validate Arbeitnow snapshots in memory. No database access."""

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

RAW_DIR = Path(__file__).resolve().parents[1] / "data" / "raw" / "arbeitnow"
logger = logging.getLogger(__name__)


@dataclass
class PreparedJob:
    raw_data: dict
    page_number: int
    record_position: int
    source_created_at: datetime
    location: str | None
    has_conflict: bool = False


@dataclass
class PreparedRun:
    observed_at: datetime
    jobs: dict[str, PreparedJob]
    total_records: int = 0
    rejected: int = 0


def read_json_file(path: Path) -> list:
    page = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(page, dict) or not isinstance(page.get("data"), list):
        raise ValueError(f"{path.name} requires a data list")
    return page["data"]


def validate_job(job: object) -> datetime:
    """Check record types and return the converted source timestamp."""
    if not isinstance(job, dict):
        raise ValueError("expected a job object")
    for field in ("slug", "company_name", "title", "description", "url"):
        value = job.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"missing or blank {field}")
    if job.get("location") is not None and not isinstance(job["location"], str):
        raise ValueError("invalid location")
    if not isinstance(job.get("remote"), bool):
        raise ValueError("invalid remote flag")
    for field in ("tags", "job_types"):
        values = job.get(field)
        if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
            raise ValueError(f"invalid {field} list")
    if type(job.get("created_at")) is not int:
        raise ValueError("expected integer created_at")
    try:
        return datetime.fromtimestamp(job["created_at"], tz=timezone.utc)
    except (OverflowError, OSError, ValueError) as error:
        raise ValueError("created_at out of range") from error


def prepare_jobs(directory: Path) -> PreparedRun:
    observed_at = datetime.strptime(directory.name, "%Y%m%dT%H%M%S%fZ")
    run = PreparedRun(observed_at.replace(tzinfo=timezone.utc), {})
    files = sorted(directory.glob("page-*.json"), key=lambda p: int(p.stem[5:]))
    if not files:
        raise ValueError("no page files")

    for number, path in enumerate(files, start=1):
        if path.name != f"page-{number:03d}.json":
            raise ValueError(f"expected page {number}, found {path.name}")
        records = read_json_file(path)
        run.total_records += len(records)
        for position, job in enumerate(records, start=1):
            try:
                created_at = validate_job(job)
            except ValueError as error:
                run.rejected += 1
                logger.warning("%s/%s row %d skipped: %s", directory.name, path.name, position, error)
                continue

            # Keep the first valid record and flag differing copies within this run.
            slug = job["slug"]
            if slug in run.jobs:
                first = run.jobs[slug]
                if first.raw_data != job:
                    first.has_conflict = True
                continue

            location = (job.get("location") or "").strip() or None
            run.jobs[slug] = PreparedJob(job, number, position, created_at, location)
    return run


def main() -> int:
    directories = sorted(path for path in RAW_DIR.iterdir() if path.is_dir())
    if not directories:
        logger.error("No extraction runs in %s", RAW_DIR)
        return 1
    slugs: set[str] = set()
    total = prepared = rejected = conflicts = failed = 0
    for directory in directories:
        try:
            run = prepare_jobs(directory)
        except (OSError, ValueError) as error:
            logger.error("Skipping run %s: %s", directory.name, error)
            failed += 1
            continue
        count = len(run.jobs)
        duplicates = run.total_records - run.rejected - count
        flagged = sum(job.has_conflict for job in run.jobs.values())
        logger.info("%s raw=%d prepared=%d rejected=%d duplicates=%d conflicts=%d",
                    directory.name, run.total_records, count, run.rejected, duplicates, flagged)
        slugs.update(run.jobs)
        total += run.total_records
        prepared += count
        rejected += run.rejected
        conflicts += flagged
    logger.info("Totals: raw=%d prepared=%d rejected=%d duplicates=%d conflicts=%d "
                "distinct_slugs=%d failed_runs=%d",
                total, prepared, rejected, total - prepared - rejected, conflicts, len(slugs), failed)
    return 1 if failed else 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    raise SystemExit(main())
