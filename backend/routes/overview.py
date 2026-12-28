"""Market totals supplied by the dbt reporting view."""

from fastapi import APIRouter, Depends
from psycopg import Connection
from psycopg.rows import dict_row
from pydantic import BaseModel, NonNegativeInt

from backend.database import get_connection
from backend.errors import APIError
from backend.documentation import success_example

router = APIRouter(tags=["Analytics"])


class MarketOverview(BaseModel):
    total_jobs: NonNegativeInt
    deduplicated_jobs: NonNegativeInt
    total_companies: NonNegativeInt
    deduplicated_companies: NonNegativeInt
    total_skills: NonNegativeInt
    deduplicated_skills: NonNegativeInt


@router.get("/overview", responses=success_example("overview"))
def market_overview(conn: Connection = Depends(get_connection, scope="function")) -> MarketOverview:
    """Count collected postings, companies and skills, also using one posting per content group."""
    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute("SET LOCAL statement_timeout = '5s'")
        cursor.execute("""
            SELECT total_jobs, deduplicated_jobs, total_companies,
                   deduplicated_companies, total_skills, deduplicated_skills
            FROM analytics.mart_market_overview
            LIMIT 2
        """)
        rows = cursor.fetchall()
    if len(rows) != 1:
        raise APIError(503, "ANALYTICS_UNAVAILABLE", "Analytics unavailable")
    return MarketOverview.model_validate(rows[0])
