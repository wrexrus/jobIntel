"""Application liveness check."""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(tags=["Health"])


class HealthResponse(BaseModel):
    status: Literal["ok"]


@router.get("/health")
async def check_health() -> HealthResponse:
    """Confirm the API is responding without contacting PostgreSQL or Airflow."""
    return HealthResponse(status="ok")
