"""Skill rankings from the dbt demand mart."""

from typing import Literal

from fastapi import APIRouter, Depends, Query
from psycopg import Connection, sql
from psycopg.rows import dict_row
from pydantic import BaseModel, Field, NonNegativeInt

from backend.database import get_connection
from backend.documentation import success_example

router = APIRouter(tags=["Analytics"])


class SkillDemand(BaseModel):
    skill_id: int
    skill_name: str
    jobs: NonNegativeInt
    demand_pct: float = Field(ge=0, le=100)


@router.get("/skills", responses=success_example("skills"))
def skill_demand(
    limit: int = Query(10, ge=1, le=100, description="Maximum results after sorting."),
    sort_by: Literal["jobs", "demand_pct", "skill_name"] = Query("jobs", description="Field used to sort results."),
    order: Literal["asc", "desc"] = Query("desc", description="Ascending or descending order."),
    deduplicated: bool = Query(False, description="Count one posting per content group."),
    conn: Connection = Depends(get_connection, scope="function"),
) -> list[SkillDemand]:
    """Rank skills by mentions or name. Percentages include jobs with no recognized skills."""
    jobs, pct = (
        ("deduplicated_jobs", "deduplicated_demand_pct")
        if deduplicated else ("total_jobs", "demand_pct")
    )
    query = sql.SQL("""
        SELECT skill_id, skill_name, {} AS jobs, {} AS demand_pct
        FROM analytics.mart_skill_demand
        ORDER BY {} {}, skill_name ASC, skill_id ASC
        LIMIT %s
    """).format(
        sql.Identifier(jobs), sql.Identifier(pct), sql.Identifier(sort_by),
        sql.SQL("ASC") if order == "asc" else sql.SQL("DESC"),
    )
    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute("SET LOCAL statement_timeout = '5s'")
        cursor.execute(query, (limit,))
        return [SkillDemand.model_validate(row) for row in cursor.fetchall()]
