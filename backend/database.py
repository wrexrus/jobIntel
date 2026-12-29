"""Read-only PostgreSQL pool for JobIntel API requests."""

import logging
import os
from collections.abc import Iterator
from pathlib import Path

from dotenv import dotenv_values
from fastapi import HTTPException, Request
from psycopg import Connection, Error
from psycopg_pool import ConnectionPool

from backend.errors import APIError


def create_pool() -> ConnectionPool:
    """Use only the API credentials, never the ingestion configuration."""
    path = Path(__file__).resolve().parents[1] / ".api.env"
    config = dotenv_values(path, interpolate=False)
    keys = ("DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD")
    if any(not config.get(key) for key in keys):
        raise RuntimeError("Missing API database settings in .api.env")
    if config["DB_USER"] != "jobintel_api" or config["DB_NAME"] != "jobintel":
        raise RuntimeError("Expected the jobintel_api role on jobintel")
    return ConnectionPool(
        kwargs={
            "host": os.getenv("JOBINTEL_API_HOST") or config["DB_HOST"],
            "port": config["DB_PORT"],
            "dbname": config["DB_NAME"],
            "user": config["DB_USER"],
            "password": config["DB_PASSWORD"],
            "application_name": "jobintel-api",
            "connect_timeout": 5,
            "options": "-c default_transaction_read_only=on",
        },
        min_size=1,
        max_size=5,
        timeout=5,
        check=ConnectionPool.check_connection,
        open=False,
    )


def get_connection(request: Request) -> Iterator[Connection]:
    """Return the connection to the pool even when a request fails."""
    try:
        with request.app.state.pool.connection() as connection:
            yield connection
    except Error as exc:
        logging.getLogger(__name__).warning("Analytics request failed (%s)", type(exc).__name__)
        raise APIError(503, "ANALYTICS_UNAVAILABLE", "Analytics unavailable") from None
