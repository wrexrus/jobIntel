"""Bounded per-worker metrics. Request data and raw URLs never enter these events."""
from collections import Counter, defaultdict, deque
from datetime import datetime, timezone
import json
import logging
from math import ceil
from time import perf_counter

from fastapi import APIRouter, Request, Response

logger = logging.getLogger("uvicorn.error")
router = APIRouter(tags=["Health"])


class Metrics:
    def __init__(self):
        self.started = perf_counter()
        self.counts = defaultdict(Counter)
        self.times = defaultdict(lambda: deque(maxlen=100))

    def record(self, route, status, elapsed):
        self.counts[route][status] += 1
        self.times[route].append(elapsed)

    def snapshot(self):
        result = {}
        for route, values in self.times.items():
            durations = sorted(values)
            counts = self.counts[route]
            result[route] = {
                "requests": sum(counts.values()),
                "statuses": dict(counts),
                "recent_samples": len(values),
                "p95_ms": durations[ceil(.95 * len(values))-1],
            }
        return result


class RequestLog:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        start = perf_counter()
        status = 500

        async def observe(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, observe)
        finally:
            route = getattr(scope.get("route"), "path", "unmatched")
            elapsed = round((perf_counter()-start)*1000, 2)
            scope["app"].state.metrics.record(route, status, elapsed)
            logger.info(json.dumps(dict(time=datetime.now(timezone.utc).isoformat(),
                                        route=route, status=status, duration_ms=elapsed)))


@router.get("/metrics", responses={200: {"content":{"application/json":{"example":{
    "uptime_seconds":60, "routes":{}, "pool":{"pool_size":1}
}}}}})
async def metrics(request: Request, response: Response):
    """Per-worker counts since startup, p95 of the last 100 requests per route and pool health."""
    response.headers["Cache-Control"] = "no-store"
    state = request.app.state
    stats = state.pool.get_stats()
    return {
        "uptime_seconds": int(perf_counter()-state.metrics.started),
        "routes": state.metrics.snapshot(),
        "pool": {k: stats[k] for k in ("pool_size", "pool_available", "requests_waiting",
                                      "requests_errors") if k in stats},
    }
