"""Correlation id and one access-log line per request (see .claude/rules/observability.md)."""

import re
from time import perf_counter
from uuid import uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from src.core.logging import correlation_id_var, get_logger
from src.infrastructure.http.routing import domain_of, route_template

CORRELATION_HEADER = "X-Correlation-ID"
TRACEPARENT_HEADER = "traceparent"
_TRACEPARENT = re.compile(r"^[0-9a-f]{2}-([0-9a-f]{32})-[0-9a-f]{16}-[0-9a-f]{2}$")
_log = get_logger("access")


def trace_id_from_traceparent(value: str | None) -> str | None:
    """The trace-id of a W3C `traceparent` header, or None when it is absent, malformed or all zeros."""
    match = _TRACEPARENT.match((value or "").strip().lower())
    if match is None or set(match.group(1)) == {"0"}:
        return None
    return match.group(1)


class CorrelationAndAccessLogMiddleware:
    """A pure ASGI middleware, not a `BaseHTTPMiddleware`: when the body of a streamed response fails after the first
    byte, the error must reach the server so it cuts the connection. `BaseHTTPMiddleware` closes the response
    cleanly instead, and a client would take a truncated download for a complete one (REQ-DOC-070)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = perf_counter()
        state = scope.setdefault("state", {})
        state["received_at"] = started  # the upload route measures throughput from here
        headers = Headers(scope=scope)
        correlation_id = (
            headers.get(CORRELATION_HEADER)
            or trace_id_from_traceparent(headers.get(TRACEPARENT_HEADER))
            or str(uuid4())
        )
        # Not reset on purpose: the outermost error handler (500s) runs after this middleware and
        # must still see the id. Each request has its own context, so nothing leaks across requests.
        correlation_id_var.set(correlation_id)
        status = 500

        async def send_with_correlation(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)[CORRELATION_HEADER] = correlation_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_correlation)
        finally:
            route_path = route_template(scope)  # template, never the raw URL
            is_health = route_path.endswith(("/healthz/liveness", "/healthz/readiness"))
            log = _log.debug if is_health else _log.info
            log(
                "request_completed",
                domain=domain_of(scope),
                method=scope["method"],
                route=route_path,
                status=status,
                duration_ms=round((perf_counter() - started) * 1000, 1),
                subject=state.get("subject"),
            )
