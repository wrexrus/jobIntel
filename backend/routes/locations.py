"""Location posting rankings from the dbt demand mart."""

from typing import Literal

from fastapi import APIRouter, Depends, Query
from psycopg import Connection, sql
from psycopg.rows import dict_row
from pydantic import BaseModel, PositiveInt

from backend.database import get_connection
from backend.errors import APIError
from backend.documentation import success_example

router = APIRouter(tags=["Analytics"])


class LocationDemand(BaseModel):
    location: str | None
    jobs: PositiveInt


@router.get("/locations", responses=success_example("locations"))
def location_demand(
    search: str | None = Query(None, max_length=100, pattern=r"\S",
                               description="Literal partial location, ignoring case."),
    include_unknown: bool = Query(False, description="Include missing locations when not searching."),
    min_jobs: int = Query(1, ge=1, description="Inclusive minimum number of postings."),
    max_jobs: int | None = Query(None, ge=1, description="Inclusive maximum number of postings."),
    limit: int = Query(10, ge=1, le=100, description="Maximum results after sorting."),
    sort_by: Literal["jobs", "location"] = Query("jobs", description="Field used to sort results."),
    order: Literal["asc", "desc"] = Query("desc", description="Ascending or descending order."),
    deduplicated: bool = Query(False, description="Count one posting per content group."),
    conn: Connection = Depends(get_connection, scope="function"),
) -> list[LocationDemand]:
    """Rank locations by postings. A null location means the source provided no known place."""
    if max_jobs is not None and max_jobs < min_jobs:
        raise APIError(422, "INVALID_JOB_RANGE", "max_jobs must be at least min_jobs")

    query = sql.SQL("""
        SELECT location, {count} AS jobs
        FROM analytics.mart_location_demand
        WHERE {count} >= %(minimum)s
          AND (%(maximum)s::numeric IS NULL OR {count} <= %(maximum)s)
          AND (%(unknown)s OR location IS NOT NULL)
          AND (%(search)s::text IS NULL OR strpos(lower(location), lower(%(search)s)) > 0)
        ORDER BY {key} {direction} NULLS LAST, location ASC NULLS LAST
        LIMIT %(limit)s
    """).format(
        count=sql.Identifier("deduplicated_jobs" if deduplicated else "total_jobs"),
        key=sql.Identifier(sort_by),
        direction=sql.SQL("ASC") if order == "asc" else sql.SQL("DESC"),
    )
    params = {
        "search": search.strip() if search else None,
        "unknown": include_unknown,
        "minimum": min_jobs,
        "maximum": max_jobs,
        "limit": limit,
    }
    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute("SET LOCAL statement_timeout = '5s'")
        cursor.execute(query, params)
        return [LocationDemand.model_validate(row) for row in cursor.fetchall()]
