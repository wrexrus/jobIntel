"""Prepare offline by default. Use --trial or --commit for pending snapshots."""

import argparse
import hashlib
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


def checksum(directory: Path) -> str:
    """Hash ordered page names and fixed-size content digests."""
    digest = hashlib.sha256()
    for path in sorted(directory.glob("page-*.json")):
        digest.update(path.name.encode() + bytes(1))
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def stop_reason(directory: Path) -> str:
    files = sorted(directory.glob("page-*.json"))
    last_page = json.loads(files[-1].read_text(encoding="utf-8"))
    if last_page["links"]["next"] is None:
        return "end_of_pages"
    if len(files) == 5:
        return "page_limit"
    raise ValueError(f"Unfinished snapshot: {directory.name}")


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


def reconcile(cursor: psycopg.Cursor, run_id: int, run: PreparedRun,
              saved: int, flagged: int) -> None:
    cursor.execute(
        """
        SELECT j.source_job_id, o.raw_data, o.page_number, o.record_position,
               o.has_conflict, o.observed_at, j.source
        FROM ingestion.job_observations o JOIN ingestion.jobs j USING (job_id)
        WHERE o.run_id = %s
        """, (run_id,),
    )
    seen = set()
    conflicts = 0
    for slug, *values in cursor:
        job = run.jobs.get(slug)
        if not job or slug in seen or values != [
            job.raw_data, job.page_number, job.record_position,
            job.has_conflict, run.observed_at, "arbeitnow",
        ]:
            raise ValueError(f"Observation mismatch for run {run_id}")
        seen.add(slug)
        conflicts += job.has_conflict
    if (len(seen), conflicts) != (saved, flagged):
        raise ValueError(f"Count mismatch for run {run_id}")


def process_run(cursor: psycopg.Cursor, directory: Path, *, backfill: bool = False) -> str:
    """Lock one run, stage its work, and leave transaction control to the caller."""
    name = directory.name
    started = datetime.strptime(name, "%Y%m%dT%H%M%S%fZ").replace(tzinfo=timezone.utc)
    digest = checksum(directory)
    if not backfill:
        cursor.execute(
            """
            INSERT INTO ingestion.extraction_runs
                (source, source_run_id, started_at, status, raw_directory)
            SELECT 'arbeitnow', %s, %s, 'unknown', %s
            WHERE NOT EXISTS (SELECT FROM ingestion.extraction_runs
                              WHERE source='arbeitnow' AND source_run_id=%s)
            ON CONFLICT (source, source_run_id) DO NOTHING
            """, (name, started, f"data/raw/arbeitnow/{name}", name),
        )
    cursor.execute(
        """
        SELECT run_id, load_status, source_checksum, status, total_records, total_pages,
               loaded_records, conflict_records
        FROM ingestion.extraction_runs
        WHERE source='arbeitnow' AND source_run_id=%s FOR UPDATE
        """, (name,),
    )
    row = cursor.fetchone()
    if not row:
        return "unregistered"
    run_id, state, previous, status, total, pages, loaded, conflicts = row
    if previous is not None and digest != previous:
        return "modified"
    if state == "partial":
        return "partial"
    cursor.execute(
        "SELECT count(*), count(*) FILTER (WHERE has_conflict) "
        "FROM ingestion.job_observations WHERE run_id=%s", (run_id,),
    )
    counts = cursor.fetchone()
    if state == "completed":
        return "skipped" if counts == (loaded, conflicts) else "inconsistent"
    if backfill:
        if state != "pending" or status != "completed":
            return "review"
    elif counts[0] or status in ("running", "failed"):
        return "review"

    try:
        # Roll back all writes for a failed run before recording its failure.
        with cursor.connection.transaction():
            run = prepare_jobs(directory)
            reason = stop_reason(directory)
            page_count = len(list(directory.glob("page-*.json")))
            if not run.jobs:
                raise ValueError("No valid jobs")
            if backfill:
                if (total, pages) != (run.total_records, page_count):
                    raise ValueError("Historical run metadata mismatch")
                saved = len(run.jobs)
                flagged = sum(j.has_conflict for j in run.jobs.values())
            else:
                saved = flagged = 0
                for batch in batched(run.jobs.values(), 100):
                    n, flags = save_batch(cursor, batch, run_id, started, name)
                    saved += n
                    flagged += flags
                if not saved:
                    raise ValueError("All job inserts failed")
                cursor.execute(
                    """
                    UPDATE ingestion.extraction_runs SET status='completed', stop_reason=%s,
                        total_pages=%s, total_records=%s WHERE run_id=%s
                    """, (reason, page_count, run.total_records, run_id),
                )
            reconcile(cursor, run_id, run, saved, flagged)
            if checksum(directory) != digest:
                raise ValueError("Snapshot changed during processing")
            rejected = run.rejected + len(run.jobs) - saved
            duplicates = run.total_records - run.rejected - len(run.jobs)
            result = "partial" if rejected else "completed"
            cursor.execute(
                """
                UPDATE ingestion.extraction_runs SET load_status=%s, source_checksum=%s,
                    loaded_records=%s, duplicate_records=%s, rejected_records=%s,
                    conflict_records=%s, loaded_at=CASE WHEN %s THEN NULL ELSE clock_timestamp() END
                WHERE run_id=%s
                """, (result, digest, saved, duplicates, rejected, flagged, backfill, run_id),
            )
    except (ValueError, KeyError, OSError, psycopg.Error) as error:
        if backfill or cursor.connection.closed:
            raise
        logger.error("Run %s failed: %s", name, type(error).__name__)
        cursor.execute(
            "UPDATE ingestion.extraction_runs SET load_status='failed', source_checksum=%s "
            "WHERE run_id=%s", (digest, run_id),
        )
        return "failed"
    logger.info("%s loaded=%d duplicates=%d rejected=%d conflicts=%d",
                name, saved, duplicates, rejected, flagged)
    return result


def snapshot_directories() -> list[Path]:
    """Ignore in-progress and interrupted downloads, including earlier attempts."""
    return sorted(path for path in RAW_DIR.iterdir()
                  if path.is_dir() and not path.name.startswith(".partial-"))


def load_runs(*, commit: bool = False, backfill: bool = False) -> int:
    from database.connection import get_connection

    directories = snapshot_directories()
    if not directories:
        raise ValueError("No snapshots found")
    issues = 0
    with get_connection() as connection:
        connection.autocommit = True
        if connection.execute("SELECT current_database(), current_user").fetchone() != (
            "jobintel", "jobintel_user"
        ):
            raise RuntimeError("Expected jobintel_user connected to jobintel")
        for directory in directories:
            try:
                with connection.transaction(force_rollback=not commit), connection.cursor() as cur:
                    result = process_run(cur, directory, backfill=backfill)
            except (OSError, ValueError, KeyError, psycopg.Error) as error:
                if connection.closed:
                    raise
                logger.error("%s: %s", directory.name, error)
                issues += 1
                continue
            logger.info("%s: %s", directory.name, result)
            issues += result not in ("completed", "skipped", "unregistered")
    logger.info("%s: %d runs need attention", "Finished" if commit else "Trial rolled back", issues)
    return int(bool(issues))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--trial", action="store_true", help="Load pending runs and roll back")
    modes.add_argument("--commit", action="store_true", help="Persist pending runs")
    parser.add_argument("--backfill", action="store_true", help="Verify and annotate legacy runs")
    args = parser.parse_args()
    if args.backfill and not (args.trial or args.commit):
        parser.error("--backfill requires --trial or --commit")
    if args.trial or args.commit:
        try:
            return load_runs(commit=args.commit, backfill=args.backfill)
        except (OSError, ValueError, RuntimeError, psycopg.Error) as error:
            logger.error("Load stopped: %s", error)
            return 1

    directories = snapshot_directories()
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
