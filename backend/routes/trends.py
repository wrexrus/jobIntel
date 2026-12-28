"""Daily posting counts from the dbt trends mart."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from psycopg import Connection, sql
from psycopg.rows import dict_row
from pydantic import BaseModel, NonNegativeInt

from backend.database import get_connection

router = APIRouter(tags=["Analytics"])


class DailyTrend(BaseModel):
    posted_date: date
    jobs: NonNegativeInt


@router.get("/trends", responses={503: {"description": "Analytics unavailable"}})
def job_trends(
    start_date: date | None = Query(None, description="First UTC posting date, inclusive."),
    end_date: date | None = Query(None, description="Last UTC posting date, inclusive."),
    sort_by: Literal["posted_date", "jobs"] = "posted_date",
    order: Literal["asc", "desc"] = "asc",
    deduplicated: bool = Query(False, description="Count one posting per content group."),
    conn: Connection = Depends(get_connection, scope="function"),
) -> list[DailyTrend]:
    """Return observed posting dates only. Missing dates are not filled with zeros."""
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status_code=422, detail="start_date cannot be after end_date")

    query = sql.SQL("""
        SELECT posted_date, {count} AS jobs
        FROM analytics.mart_job_trends
        WHERE (%(start)s::date IS NULL OR posted_date >= %(start)s)
          AND (%(end)s::date IS NULL OR posted_date <= %(end)s)
        ORDER BY {key} {direction}, posted_date ASC
    """).format(
        count=sql.Identifier("deduplicated_jobs" if deduplicated else "total_jobs"),
        key=sql.Identifier(sort_by),
        direction=sql.SQL("ASC") if order == "asc" else sql.SQL("DESC"),
    )
    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute("SET LOCAL statement_timeout = '5s'")
        cursor.execute(query, {"start": start_date, "end": end_date})
        return [DailyTrend.model_validate(row) for row in cursor.fetchall()]
