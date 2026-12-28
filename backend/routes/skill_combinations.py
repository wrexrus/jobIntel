"""Rank skill pairs observed together in job postings."""

from typing import Literal

from fastapi import APIRouter, Depends, Query
from psycopg import Connection, sql
from psycopg.rows import dict_row
from pydantic import BaseModel, Field, PositiveInt

from backend.database import get_connection
from backend.documentation import success_example

router = APIRouter(tags=["Analytics"])


class SkillCombination(BaseModel):
    skill_a_id: int
    skill_a_name: str
    skill_b_id: int
    skill_b_name: str
    jobs: PositiveInt
    demand_pct: float = Field(ge=0, le=100)


@router.get("/skill-combinations", responses=success_example("skill-combinations"))
def skill_combinations(
    skill: str | None = Query(None, max_length=100, pattern=r"\S",
                              description="Exact name on either side, ignoring case."),
    min_jobs: int = Query(1, ge=1, description="Inclusive minimum number of postings."),
    limit: int = Query(10, ge=1, le=100, description="Maximum results after sorting."),
    sort_by: Literal["jobs", "demand_pct", "skill_a_name", "skill_b_name"] = Query("jobs", description="Field used to sort results."),
    order: Literal["asc", "desc"] = Query("desc", description="Ascending or descending order."),
    deduplicated: bool = Query(False, description="Count one posting per content group."),
    conn: Connection = Depends(get_connection, scope="function"),
) -> list[SkillCombination]:
    """Demand is the percentage of all postings in the chosen mode, even when filtering."""
    count = sql.Identifier("deduplicated_jobs" if deduplicated else "total_jobs")
    query = sql.SQL("""
        SELECT p.skill_a_id, p.skill_a_name, p.skill_b_id, p.skill_b_name,
               p.{count} AS jobs,
               round(100.0 * p.{count} / nullif(m.{count}, 0), 2) AS demand_pct
        FROM analytics.mart_skill_combinations AS p
        CROSS JOIN analytics.mart_market_overview AS m
        WHERE p.{count} >= %(minimum)s
          AND (%(skill)s::text IS NULL OR lower(%(skill)s) IN
               (lower(p.skill_a_name), lower(p.skill_b_name)))
        ORDER BY {key} {direction}, p.skill_a_name, p.skill_b_name,
                 p.skill_a_id, p.skill_b_id
        LIMIT %(limit)s
    """).format(
        count=count, key=sql.Identifier(sort_by),
        direction=sql.SQL("ASC") if order == "asc" else sql.SQL("DESC"),
    )
    params = {"skill": skill.strip() if skill else None, "minimum": min_jobs, "limit": limit}
    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute("SET LOCAL statement_timeout = '5s'")
        cursor.execute(query, params)
        return [SkillCombination.model_validate(row) for row in cursor.fetchall()]
