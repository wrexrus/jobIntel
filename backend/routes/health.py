"""Application liveness and reporting database readiness."""

import logging
from typing import Literal

import psycopg
from fastapi import APIRouter, Request, Response
from pydantic import BaseModel

router = APIRouter(tags=["Health"])
logger = logging.getLogger(__name__)

# PostgreSQL checks view existence and SELECT permissions without reading rows.
CHECK_MARTS = """
    SELECT 1 FROM analytics.mart_market_overview
    UNION ALL SELECT 1 FROM analytics.mart_skill_demand
    UNION ALL SELECT 1 FROM analytics.mart_skill_combinations
    UNION ALL SELECT 1 FROM analytics.mart_company_hiring
    UNION ALL SELECT 1 FROM analytics.mart_location_demand
    UNION ALL SELECT 1 FROM analytics.mart_job_trends
    LIMIT 0
"""


class HealthResponse(BaseModel):
    status: Literal["ok"]


@router.get("/health")
async def check_health() -> HealthResponse:
    """Confirm the API is responding without contacting PostgreSQL or Airflow."""
    return HealthResponse(status="ok")


class ReadinessResponse(BaseModel):
    status: Literal["ready", "not_ready"]


@router.get("/ready", responses={503: {"model": ReadinessResponse}})
def check_readiness(request: Request, response: Response) -> ReadinessResponse:
    """Check PostgreSQL connectivity and access to all six reporting views."""
    response.headers["Cache-Control"] = "no-store"
    try:
        with request.app.state.pool.connection(timeout=2) as conn:
            conn.execute("SET LOCAL statement_timeout = '2s'")
            conn.execute(CHECK_MARTS)
    except psycopg.Error as exc:
        logger.warning("Database readiness failed (%s)", type(exc).__name__)
        response.status_code = 503
        return ReadinessResponse(status="not_ready")
    return ReadinessResponse(status="ready")
