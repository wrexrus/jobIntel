"""Prepare offline by default. Use --trial or --commit for pending snapshots."""

import argparse
import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from itertools import batched
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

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


def register_run(cursor: psycopg.Cursor, run: PreparedRun, directory: Path) -> int | None:
    files = sorted(directory.glob("page-*.json"))
    if not run.jobs or not files:
        raise ValueError(f"No valid records in {directory.name}")
    last_page = json.loads(files[-1].read_text(encoding="utf-8"))
    if last_page["links"]["next"] is None:
        reason = "end_of_pages"
    elif len(files) == 5:
        reason = "page_limit"
    else:
        raise ValueError(f"Unfinished snapshot: {directory.name}")
    cursor.execute(
        """
        INSERT INTO ingestion.extraction_runs
            (source, source_run_id, started_at, status, stop_reason,
             total_pages, total_records, raw_directory)
        VALUES ('arbeitnow', %s, %s, 'completed', %s, %s, %s, %s)
        ON CONFLICT (source, source_run_id) DO NOTHING
        RETURNING run_id
        """,
        (directory.name, run.observed_at, reason, len(files),
         run.total_records, directory.relative_to(RAW_DIR.parents[2]).as_posix()),
    )
    row = cursor.fetchone()
    return row[0] if row else None


def save_job(cursor: psycopg.Cursor, job: PreparedJob, observed_at: datetime) -> int:
    raw = job.raw_data
    cursor.execute(
        """
        INSERT INTO ingestion.jobs
            (source, source_job_id, company_name, title, description, location,
             remote, url, tags, job_types, source_created_at, first_seen_at, last_seen_at)
        VALUES ('arbeitnow', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (source, source_job_id) DO UPDATE SET
            first_seen_at = LEAST(jobs.first_seen_at, EXCLUDED.first_seen_at),
            last_seen_at = GREATEST(jobs.last_seen_at, EXCLUDED.last_seen_at),
            company_name = CASE WHEN EXCLUDED.last_seen_at > jobs.last_seen_at
                THEN EXCLUDED.company_name ELSE jobs.company_name END,
            title = CASE WHEN EXCLUDED.last_seen_at > jobs.last_seen_at
                THEN EXCLUDED.title ELSE jobs.title END,
            description = CASE WHEN EXCLUDED.last_seen_at > jobs.last_seen_at
                THEN EXCLUDED.description ELSE jobs.description END,
            location = CASE WHEN EXCLUDED.last_seen_at > jobs.last_seen_at
                THEN EXCLUDED.location ELSE jobs.location END,
            remote = CASE WHEN EXCLUDED.last_seen_at > jobs.last_seen_at
                THEN EXCLUDED.remote ELSE jobs.remote END,
            url = CASE WHEN EXCLUDED.last_seen_at > jobs.last_seen_at
                THEN EXCLUDED.url ELSE jobs.url END,
            tags = CASE WHEN EXCLUDED.last_seen_at > jobs.last_seen_at
                THEN EXCLUDED.tags ELSE jobs.tags END,
            job_types = CASE WHEN EXCLUDED.last_seen_at > jobs.last_seen_at
                THEN EXCLUDED.job_types ELSE jobs.job_types END,
            source_created_at = CASE WHEN EXCLUDED.last_seen_at > jobs.last_seen_at
                THEN EXCLUDED.source_created_at ELSE jobs.source_created_at END
        RETURNING job_id
        """,
        (raw["slug"], raw["company_name"], raw["title"], raw["description"],
         job.location, raw["remote"], raw["url"], raw["tags"], raw["job_types"],
         job.source_created_at, observed_at, observed_at),
    )
    return cursor.fetchone()[0]


def save_observation(cursor: psycopg.Cursor, job: PreparedJob, job_id: int,
                     run_id: int, observed_at: datetime) -> None:
    cursor.execute(
        """
        INSERT INTO ingestion.job_observations
            (job_id, run_id, observed_at, raw_data, page_number, record_position, has_conflict)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (job_id, run_id, observed_at, Jsonb(job.raw_data), job.page_number,
         job.record_position, job.has_conflict),
    )


def save_batch(cursor: psycopg.Cursor, batch: tuple[PreparedJob, ...],
               run_id: int, observed_at: datetime, run_name: str) -> tuple[int, int]:
    """Use one savepoint per batch and isolate bad records only on failure."""
    try:
        with cursor.connection.transaction():
            for job in batch:
                job_id = save_job(cursor, job, observed_at)
                save_observation(cursor, job, job_id, run_id, observed_at)
    except psycopg.DataError as error:
        if len(batch) == 1:
            job = batch[0]
            logger.warning("%s/page-%03d.json row %d skipped: %s", run_name,
                           job.page_number, job.record_position, type(error).__name__)
            return 0, 0
        # The failed batch has rolled back, including any partial pairs.
        results = [save_batch(cursor, (job,), run_id, observed_at, run_name) for job in batch]
        return sum(n for n, _ in results), sum(n for _, n in results)
    return len(batch), sum(job.has_conflict for job in batch)


def load_pending(cursor: psycopg.Cursor) -> tuple[int, int]:
    """Stage pending runs together. The caller controls commit or rollback."""
    cursor.execute("SELECT current_database(), current_user")
    if cursor.fetchone() != ("jobintel", "jobintel_user"):
        raise RuntimeError("Expected jobintel_user connected to jobintel")
    cursor.execute("SELECT source_run_id FROM ingestion.extraction_runs WHERE source='arbeitnow'")
    registered = {row[0] for row in cursor}
    loaded = observations = 0
    directories = sorted(path for path in RAW_DIR.iterdir() if path.is_dir())
    if not directories:
        raise ValueError("No snapshots found")
    for directory in directories:
        if directory.name in registered:
            logger.info("Skipping registered run %s", directory.name)
            continue
        run = prepare_jobs(directory)
        run_id = register_run(cursor, run, directory)
        if run_id is None:  # Another loader registered this run first.
            logger.info("Skipping registered run %s", directory.name)
            continue
        saved = flagged = 0
        for batch in batched(run.jobs.values(), 100):
            count, conflicts = save_batch(cursor, batch, run_id, run.observed_at, directory.name)
            saved += count
            flagged += conflicts

        cursor.execute(
            """
            SELECT count(DISTINCT o.job_id), count(*),
                   count(*) FILTER (WHERE o.has_conflict),
                   count(*) FILTER (WHERE j.source_job_id IS DISTINCT FROM o.raw_data->>'slug')
            FROM ingestion.job_observations o
            JOIN ingestion.jobs j USING (job_id)
            WHERE o.run_id = %s
            """, (run_id,),
        )
        if not saved or cursor.fetchone() != (saved, saved, flagged, 0):
            raise RuntimeError("Run reconciliation failed")
        logger.info("run=%s raw=%d observations=%d conflicts=%d rejected=%d",
                    directory.name, run.total_records, saved, flagged,
                    run.rejected + len(run.jobs) - saved)
        loaded += 1
        observations += saved
    return loaded, observations


def load_runs(*, commit: bool = False) -> None:
    from database.connection import get_connection

    with get_connection() as connection:
        with connection.transaction(force_rollback=not commit), connection.cursor() as cursor:
            loaded, observations = load_pending(cursor)
    logger.info("%s: runs=%d observations=%d", "Committed" if commit else "Trial rolled back",
                loaded, observations)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--trial", action="store_true", help="Load pending runs and roll back")
    modes.add_argument("--commit", action="store_true", help="Persist pending runs")
    args = parser.parse_args()
    if args.trial or args.commit:
        try:
            load_runs(commit=args.commit)
        except (OSError, ValueError, RuntimeError, psycopg.Error) as error:
            logger.error("Load stopped: %s", error)
            return 1
        return 0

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
