"""Prometheus metrics: request counter and latency histogram, plus the scrape endpoint.

Labels have low cardinality on purpose: the route *template* (never the raw URL), the method and the
status code. Run ONE uvicorn worker per pod (Kubernetes scales pods): prometheus_client's default
registry is per process.
"""

from time import perf_counter

from fastapi import APIRouter
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from src.infrastructure.http.routing import route_template

REQUESTS = Counter("http_requests_total", "Total HTTP requests", ["method", "route", "status"])
LATENCY = Histogram("http_request_duration_seconds", "HTTP request duration in seconds", ["method", "route"])


class MetricsMiddleware:
    """A pure ASGI middleware: see `CorrelationAndAccessLogMiddleware` for why `BaseHTTPMiddleware` is not used."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = perf_counter()
        status = 500

        async def send_and_note_status(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_and_note_status)
        finally:
            route = route_template(scope)
            REQUESTS.labels(scope["method"], route, str(status)).inc()
            LATENCY.labels(scope["method"], route).observe(perf_counter() - started)


# Mounted at the root of the application (not under a domain): a Prometheus scrape inside the cluster.
router = APIRouter(tags=["metrics"])


@router.get("/metrics", include_in_schema=False)
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
