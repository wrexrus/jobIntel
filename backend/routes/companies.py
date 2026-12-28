"""Company posting rankings from the dbt hiring mart."""

from typing import Literal

from fastapi import APIRouter, Depends, Query
from psycopg import Connection, sql
from psycopg.rows import dict_row
from pydantic import BaseModel, PositiveInt

from backend.database import get_connection
from backend.errors import APIError
from backend.documentation import success_example

router = APIRouter(tags=["Analytics"])


class CompanyHiring(BaseModel):
    company_name: str
    jobs: PositiveInt


@router.get("/companies", responses=success_example("companies"))
def company_hiring(
    search: str | None = Query(None, max_length=100, pattern=r"\S",
                               description="Literal partial company name, ignoring case."),
    min_jobs: int = Query(1, ge=1, description="Inclusive minimum number of postings."),
    max_jobs: int | None = Query(None, ge=1, description="Inclusive maximum number of postings."),
    limit: int = Query(10, ge=1, le=100, description="Maximum results after sorting."),
    sort_by: Literal["jobs", "company_name"] = Query("jobs", description="Field used to sort results."),
    order: Literal["asc", "desc"] = Query("desc", description="Ascending or descending order."),
    deduplicated: bool = Query(False, description="Count one posting per content group."),
    conn: Connection = Depends(get_connection, scope="function"),
) -> list[CompanyHiring]:
    """Rank employers by collected postings. Both job count bounds are inclusive."""
    if max_jobs is not None and max_jobs < min_jobs:
        raise APIError(422, "INVALID_JOB_RANGE", "max_jobs must be at least min_jobs")

    query = sql.SQL("""
        SELECT company_name, {count} AS jobs
        FROM analytics.mart_company_hiring
        WHERE {count} >= %(minimum)s
          AND (%(maximum)s::numeric IS NULL OR {count} <= %(maximum)s)
          AND strpos(lower(company_name), lower(%(search)s)) > 0
        ORDER BY {key} {direction}, company_name ASC
        LIMIT %(limit)s
    """).format(
        count=sql.Identifier("deduplicated_jobs" if deduplicated else "total_jobs"),
        key=sql.Identifier(sort_by),
        direction=sql.SQL("ASC") if order == "asc" else sql.SQL("DESC"),
    )
    params = {"search": (search or "").strip(), "minimum": min_jobs,
              "maximum": max_jobs, "limit": limit}
    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute("SET LOCAL statement_timeout = '5s'")
        cursor.execute(query, params)
        return [CompanyHiring.model_validate(row) for row in cursor.fetchall()]
