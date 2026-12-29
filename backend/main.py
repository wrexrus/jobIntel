"""Application entry point for Uvicorn."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware

from backend import monitoring
from backend.database import create_pool
from backend.errors import ErrorResponse, register_error_handlers
from backend.documentation import API_DESCRIPTION, TAGS
from backend.routes import assistant, companies, health, jobs, locations, overview, resume, semantic, skill_combinations, skills, trends


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Share one pool per worker and release it on shutdown."""
    app.state.metrics = monitoring.Metrics()
    pool = create_pool()
    app.state.pool = pool
    try:
        pool.open()
        yield
    finally:
        await run_in_threadpool(pool.close)


app = FastAPI(
    lifespan=lifespan,
    responses={500: {"model": ErrorResponse}},
    title="JobIntel API",
    version="0.1.0",
    description=API_DESCRIPTION,
    openapi_tags=TAGS,
)
app.state.frontend_origins = ("http://localhost:5173", "http://127.0.0.1:5173")
app.add_middleware(
    CORSMiddleware,
    allow_origins=app.state.frontend_origins,
    allow_methods=["GET", "POST"],
    allow_credentials=False,
)
app.state.metrics = monitoring.Metrics()
app.add_middleware(monitoring.RequestLog)
register_error_handlers(app)
app.include_router(monitoring.router, prefix="/api/v1")
app.include_router(health.router, prefix="/api/v1")
for module in (overview, skills, skill_combinations, companies, locations, trends, jobs, semantic, resume, assistant):
    app.include_router(
        module.router,
        prefix="/api/v1",
        responses={422: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
    )
