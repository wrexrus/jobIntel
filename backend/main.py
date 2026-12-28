"""Application entry point for Uvicorn."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool

from backend.database import create_pool
from backend.routes import companies, health, locations, overview, skill_combinations, skills, trends


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Share one pool per worker and release it on shutdown."""
    pool = create_pool()
    app.state.pool = pool
    try:
        pool.open()
        yield
    finally:
        await run_in_threadpool(pool.close)


app = FastAPI(
    lifespan=lifespan,
    title="JobIntel API",
    version="0.1.0",
    description="HTTP API for JobIntel job market analytics.",
)
app.include_router(health.router, prefix="/api/v1")
app.include_router(overview.router, prefix="/api/v1")
app.include_router(skills.router, prefix="/api/v1")
app.include_router(skill_combinations.router, prefix="/api/v1")
app.include_router(companies.router, prefix="/api/v1")
app.include_router(locations.router, prefix="/api/v1")
app.include_router(trends.router, prefix="/api/v1")
