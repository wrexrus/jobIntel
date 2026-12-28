"""Application liveness and reporting database readiness."""

import logging
from typing import Literal

import psycopg
from fastapi import APIRouter, Request, Response
from pydantic import BaseModel

from backend.errors import APIError, ErrorResponse
from backend.documentation import success_example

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
    UNION ALL SELECT 1 FROM analytics.mart_job_search
    LIMIT 0
"""


class HealthResponse(BaseModel):
    status: Literal["ok"]


@router.get("/health", responses=success_example("health"))
async def check_health() -> HealthResponse:
    """Confirm the API is responding without contacting PostgreSQL or Airflow."""
    return HealthResponse(status="ok")


class ReadinessResponse(BaseModel):
    status: Literal["ready"]


@router.get("/ready", responses={**success_example("ready"), 503: {"model": ErrorResponse}})
def check_readiness(request: Request, response: Response) -> ReadinessResponse:
    """Check PostgreSQL connectivity and access to all seven reporting views."""
    response.headers["Cache-Control"] = "no-store"
    try:
        with request.app.state.pool.connection(timeout=2) as conn:
            conn.execute("SET LOCAL statement_timeout = '2s'")
            conn.execute(CHECK_MARTS)
    except psycopg.Error as exc:
        logger.warning("Database readiness failed (%s)", type(exc).__name__)
        raise APIError(503, "NOT_READY", "Database not ready") from None
    return ReadinessResponse(status="ready")
