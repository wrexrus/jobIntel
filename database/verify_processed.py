"""Compare committed processing results against a consistent, read-only snapshot."""

import psycopg
from psycopg.rows import dict_row

from database.connection import get_connection
from database.process import prepare, _verify


def main() -> None:
    with get_connection() as conn:
        conn.read_only = True
        conn.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
        if conn.execute("SELECT current_database(), current_user").fetchone() != (
            "jobintel", "jobintel_user"
        ):
            raise RuntimeError("Unexpected database or role")
        with conn.cursor(row_factory=dict_row) as source:
            rows = source.execute("""
                SELECT job_id, company_name, title, location, description, remote,
                       source_created_at, tags, job_types FROM ingestion.jobs
            """).fetchall()
        if not rows:
            raise ValueError("No source jobs to verify")
        batch = prepare(rows)
        with conn.cursor() as cur:
            _verify(cur, batch)
        print(f"Verified {len(batch.jobs)} jobs and {len(batch.mentions)} skill links.")


if __name__ == "__main__":
    main()
