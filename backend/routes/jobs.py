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
        # Keep large previews out of the count and sort. When filtering on skill,
        # carry the aggregated skills forward so we only compute them once.
        skill_filter = sql.SQL("""
              AND EXISTS (
                  SELECT 1 FROM unnest(skills) AS s(name) WHERE lower(s.name) = lower(%(skill)s)
              )""") if skill else sql.SQL("")
        query = sql.SQL("""
          WITH matches AS (
            SELECT job_id, {key} {extra}
            FROM analytics.mart_job_search
            WHERE (%(search)s::text IS NULL
                   OR strpos(lower(job_title), lower(%(search)s)) > 0
                   OR strpos(lower(company_name), lower(%(search)s)) > 0)
              AND (%(title)s::text IS NULL OR strpos(lower(job_title), lower(%(title)s)) > 0)
              AND (%(company)s::text IS NULL OR strpos(lower(company_name), lower(%(company)s)) > 0)
              AND (%(location)s::text IS NULL OR strpos(lower(location), lower(%(location)s)) > 0)
              {skill_filter}
              AND (%(remote)s::boolean IS NULL OR is_remote = %(remote)s)
              AND (%(start)s::date IS NULL OR posted_date >= %(start)s)
              AND (%(end)s::date IS NULL OR posted_date <= %(end)s)
              AND (NOT %(deduplicated)s OR NOT is_duplicate)
          ), selected AS MATERIALIZED (
            SELECT * FROM matches
            ORDER BY {key} {direction}, job_id {direction}
            LIMIT %(limit)s OFFSET %(offset)s
          )
          SELECT (SELECT count(*) FROM matches) AS total_jobs,
                 json_agg(result ORDER BY result.{key} {direction}, result.job_id {direction}) AS items
          FROM (
            SELECT j.job_id, j.job_title, j.company_name, j.location, j.posted_date,
                   j.is_remote, j.is_duplicate, {skill_source}.skills, j.description_preview
            FROM selected s
            CROSS JOIN LATERAL (
              SELECT * FROM analytics.mart_job_search
              WHERE job_id = s.job_id LIMIT 1
            ) j
          ) result
        """).format(
            extra=sql.SQL(", skills" if skill else ""),
            skill_source=sql.SQL("s" if skill else "j"),
            skill_filter=skill_filter,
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
