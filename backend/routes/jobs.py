"""Search individual postings through the read-only dbt view."""

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from psycopg import Connection, sql
from psycopg.rows import dict_row
from pydantic import BaseModel, Field, StringConstraints

from backend.database import get_connection
from backend.errors import APIError
from backend.documentation import success_example

router = APIRouter(tags=["Jobs"])
SearchText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]


class JobPreview(BaseModel):
    job_id: int
    job_title: str
    company_name: str
    location: str | None
    posted_date: date
    is_remote: bool
    is_duplicate: bool
    skills: list[str]
    description_preview: str = Field(max_length=240)


class JobPage(BaseModel):
    items: list[JobPreview]
    page: int
    page_size: int
    total_jobs: int
    total_pages: int
    has_previous: bool
    has_next: bool


@router.get("/jobs", responses=success_example("jobs"))
def search_jobs(
    search: SearchText | None = Query(None, description="Partial title or company name."),
    title: SearchText | None = Query(None, description="Partial job title."),
    company: SearchText | None = Query(None, description="Partial employer name."),
    skill: SearchText | None = Query(None, description="Exact recognized skill, ignoring case."),
    location: SearchText | None = Query(None, description="Partial location label."),
    remote: bool | None = Query(None, description="Omit for both remote flag values."),
    start_date: date | None = Query(None, description="First UTC posting date, inclusive."),
    end_date: date | None = Query(None, description="Last UTC posting date, inclusive."),
    deduplicated: bool = Query(False, description="Keep only the representative of each content group."),
    sort_by: Literal["posted_date", "job_title", "company_name"] = Query("posted_date", description="Field used to sort results."),
    order: Literal["asc", "desc"] = Query("desc", description="Ascending or descending order."),
    page: int = Query(1, ge=1, le=2_147_483_647, description="One-based page number."),
    page_size: int | None = Query(None, ge=1, le=100, description="Defaults to 20."),
    limit: int | None = Query(None, ge=1, le=100, description="Legacy alias for page_size."),
    conn: Connection = Depends(get_connection, scope="function"),
) -> JobPage:
    """Combine filters with AND. Search matches title or company. Pages beyond the last retain totals."""
    if start_date and end_date and start_date > end_date:
        raise APIError(422, "INVALID_DATE_RANGE", "start_date cannot be after end_date")

    if page_size is not None and limit is not None and limit != page_size:
        raise APIError(422, "CONFLICTING_PAGE_SIZE", "limit and page_size must agree")
    size = page_size or limit or 20
    params = {
        "search": search, "title": title, "company": company, "location": location,
        "skill": skill, "remote": remote, "start": start_date, "end": end_date,
        "deduplicated": deduplicated, "limit": size, "offset": (page - 1) * size,
    }
    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute("SET LOCAL statement_timeout = '5s'")
        # Count and slice the same snapshot, even when the requested page is empty.
        query = sql.SQL("""
          WITH matches AS (
            SELECT job_id, job_title, company_name, location, posted_date,
                   is_remote, is_duplicate, skills, description_preview
            FROM analytics.mart_job_search
            WHERE (%(search)s::text IS NULL
                   OR strpos(lower(job_title), lower(%(search)s)) > 0
                   OR strpos(lower(company_name), lower(%(search)s)) > 0)
              AND (%(title)s::text IS NULL OR strpos(lower(job_title), lower(%(title)s)) > 0)
              AND (%(company)s::text IS NULL OR strpos(lower(company_name), lower(%(company)s)) > 0)
              AND (%(location)s::text IS NULL OR strpos(lower(location), lower(%(location)s)) > 0)
              AND (%(skill)s::text IS NULL OR EXISTS (
                  SELECT 1 FROM unnest(skills) AS s(name) WHERE lower(s.name) = lower(%(skill)s)
              ))
              AND (%(remote)s::boolean IS NULL OR is_remote = %(remote)s)
              AND (%(start)s::date IS NULL OR posted_date >= %(start)s)
              AND (%(end)s::date IS NULL OR posted_date <= %(end)s)
              AND (NOT %(deduplicated)s OR NOT is_duplicate)
          )
          SELECT count(*) AS total_jobs, (
              SELECT json_agg(result)
              FROM (
                  SELECT * FROM matches
                  ORDER BY {key} {direction}, job_id {direction}
                  LIMIT %(limit)s OFFSET %(offset)s
              ) AS result
          ) AS items
          FROM matches
        """).format(
            key=sql.Identifier(sort_by),
            direction=sql.SQL("ASC") if order == "asc" else sql.SQL("DESC"),
        )
        cursor.execute(query, params)
        result = cursor.fetchone()
    total = result["total_jobs"]
    pages = (total + size - 1) // size
    return JobPage(
        items=result["items"] or [], page=page, page_size=size,
        total_jobs=total, total_pages=pages,
        has_previous=page > 1 and pages > 0, has_next=page < pages,
    )
