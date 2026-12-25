"""Process current jobs. Roll back by default or use --commit to persist verified results."""

import argparse
from dataclasses import dataclass

import psycopg
from psycopg.rows import dict_row

from database.connection import get_connection
from processing.dates import utc_date
from processing.quality import review_jobs
from processing.skills import extract_skills


@dataclass
class Batch:
    jobs: list[tuple]
    mentions: set[tuple[int, str]]


def prepare(rows: list[dict]) -> Batch:
    jobs = []
    mentions = set()
    for row in review_jobs(rows):
        missing = set(row["missing_fields"]) - {"location", "tags", "job_types"}
        if missing:
            raise ValueError(f"Job {row['job_id']} missing required fields: {sorted(missing)}")
        jobs.append((
            row["job_id"], row["title"], row["company_name"], row["location"],
            row["description"], utc_date(row["source_created_at"]), row["remote"],
            list(row["missing_fields"]), row["content_group_id"],
        ))
        mentions.update((row["job_id"], name) for name in extract_skills(row["description"]))
    return Batch(jobs, mentions)


_COLUMNS = """job_id, standardized_title, company_name, standardized_location,
              clean_description, posted_date, remote, missing_fields, content_group_id"""

_UPSERT = f"""
    INSERT INTO processed.jobs AS j ({_COLUMNS})
    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
    ON CONFLICT (job_id) DO UPDATE SET
        standardized_title = excluded.standardized_title,
        company_name = excluded.company_name,
        standardized_location = excluded.standardized_location,
        clean_description = excluded.clean_description,
        posted_date = excluded.posted_date,
        remote = excluded.remote,
        missing_fields = excluded.missing_fields,
        content_group_id = excluded.content_group_id,
        processed_at = CURRENT_TIMESTAMP
    WHERE (j.standardized_title, j.company_name, j.standardized_location,
           j.clean_description, j.posted_date, j.remote, j.missing_fields, j.content_group_id)
       IS DISTINCT FROM
          (excluded.standardized_title, excluded.company_name, excluded.standardized_location,
           excluded.clean_description, excluded.posted_date, excluded.remote,
           excluded.missing_fields, excluded.content_group_id)
"""


def _sync(cur: psycopg.Cursor, batch: Batch, *, commit: bool) -> int:
    """Apply one complete snapshot and return the number of changed rows."""
    cur.executemany(_UPSERT, batch.jobs)
    changed = cur.rowcount
    skills = {name.casefold(): sid for sid, name in cur.execute(
        "SELECT skill_id, skill_name FROM processed.skills"
    )}
    # Trial IDs bypass nextval(), which would otherwise survive a rollback.
    next_id = min([0, *skills.values()]) - 1
    for name in sorted({name for _, name in batch.mentions}):
        if name.casefold() not in skills:
            if commit:
                cur.execute("""
                    INSERT INTO processed.skills (skill_name) VALUES (%s) RETURNING skill_id
                """, (name,))
                skills[name.casefold()] = cur.fetchone()[0]
            else:
                cur.execute("""
                    INSERT INTO processed.skills (skill_id, skill_name)
                    OVERRIDING SYSTEM VALUE VALUES (%s, %s)
                """, (next_id, name))
                skills[name.casefold()] = next_id
                next_id -= 1
            changed += 1

    desired = {(job, skills[name.casefold()]) for job, name in batch.mentions}
    existing = set(cur.execute("SELECT job_id, skill_id FROM processed.job_skills"))
    obsolete = existing - desired
    added = desired - existing
    if obsolete:
        cur.executemany("DELETE FROM processed.job_skills WHERE job_id=%s AND skill_id=%s",
                        sorted(obsolete))
    if added:
        cur.executemany("INSERT INTO processed.job_skills (job_id, skill_id) VALUES (%s,%s)",
                        sorted(added))
    return changed + len(obsolete) + len(added)


def _verify(cur: psycopg.Cursor, batch: Batch) -> None:
    # Check deferred group references before reporting success in either mode.
    cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
    stored = cur.execute(f"SELECT {_COLUMNS} FROM processed.jobs ORDER BY job_id").fetchall()
    if stored != batch.jobs:
        raise ValueError("Stored jobs differ from prepared data")
    links = cur.execute("""
        SELECT job_id, skill_name FROM processed.job_skills
        JOIN processed.skills USING (skill_id)
    """)
    if {(job, name.casefold()) for job, name in links} != {
        (job, name.casefold()) for job, name in batch.mentions
    }:
        raise ValueError("Stored skill links differ from extracted mentions")


def run_processing(*, commit: bool = False) -> None:
    with get_connection() as conn:
        conn.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
        with conn.transaction(force_rollback=not commit), conn.cursor() as cur:
            if cur.execute("SELECT current_database(), current_user").fetchone() != (
                "jobintel", "jobintel_user"
            ):
                raise RuntimeError("Expected jobintel_user connected to jobintel")
            with conn.cursor(row_factory=dict_row) as source:
                rows = source.execute("""
                    SELECT job_id, company_name, title, location, description, remote,
                           source_created_at, tags, job_types FROM ingestion.jobs
                """).fetchall()
            if not rows:
                raise ValueError("No source jobs to process")
            batch = prepare(rows)
            changed = _sync(cur, batch, commit=commit)
            _verify(cur, batch)
            if _sync(cur, batch, commit=commit) != 0:
                raise ValueError("Replay changed rows")
            _verify(cur, batch)
    outcome = "Committed" if commit else "Rolled back"
    print(f"{outcome} {changed} changes. Verified {len(batch.jobs)} jobs, "
          f"{len({s for _, s in batch.mentions})} skills and {len(batch.mentions)} links. "
          "Replay changed 0 rows.")


def run_trial() -> None:
    run_processing(commit=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--commit", action="store_true", help="Persist verified changes")
    run_processing(commit=parser.parse_args().commit)
