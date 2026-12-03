"""A body that fails after the first byte must reach the server, so it cuts the connection (REQ-DOC-070, D-10).

With a `BaseHTTPMiddleware` the response was closed cleanly after the error and a truncated ZIP looked complete. These
tests run the middlewares as ASGI callables, with no framework in between, and look at the messages they let through.
"""

import pytest
from starlette.types import Message, Receive, Scope, Send

from src.infrastructure.http.metrics import MetricsMiddleware
from src.infrastructure.http.middleware import CORRELATION_HEADER, CorrelationAndAccessLogMiddleware


async def _failing_stream(scope: Scope, receive: Receive, send: Send) -> None:
    await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/zip")]})
    await send({"type": "http.response.body", "body": b"first", "more_body": True})
    raise OSError("the repository failed")


async def _complete_stream(scope: Scope, receive: Receive, send: Send) -> None:
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": b"first", "more_body": True})
    await send({"type": "http.response.body", "body": b"", "more_body": False})


def _scope() -> Scope:
    return {
        "type": "http",
        "method": "POST",
        "path": "/documents/v1/downloads",
        "headers": [(b"x-correlation-id", b"abc-123")],
        "state": {},
    }


async def _receive() -> Message:
    return {"type": "http.request", "body": b"", "more_body": False}


async def _run(middleware: object, scope: Scope) -> list[Message]:
    sent: list[Message] = []

    async def send(message: Message) -> None:
        sent.append(message)

    await middleware(scope, _receive, send)  # type: ignore[operator]
    return sent


def _both(app):
    return {
        "metrics": MetricsMiddleware(app),
        "correlation": CorrelationAndAccessLogMiddleware(app),
        "both": CorrelationAndAccessLogMiddleware(MetricsMiddleware(app)),
    }


@pytest.mark.parametrize("name", ["metrics", "correlation", "both"])
async def test_an_error_after_the_first_byte_reaches_the_server_and_the_response_is_not_closed(name):
    sent: list[Message] = []

    async def send(message: Message) -> None:
        sent.append(message)

    with pytest.raises(OSError, match="the repository failed"):
        await _both(_failing_stream)[name](_scope(), _receive, send)

    bodies = [m for m in sent if m["type"] == "http.response.body"]
    assert [m["body"] for m in bodies] == [b"first"]
    assert all(m.get("more_body") for m in bodies)  # nobody sent the closing message


async def test_a_complete_response_passes_through_unchanged():
    sent = await _run(_both(_complete_stream)["both"], _scope())

    assert [m["type"] for m in sent] == ["http.response.start", "http.response.body", "http.response.body"]
    assert sent[-1]["more_body"] is False


async def test_the_correlation_id_is_added_to_the_response_and_is_the_one_asked_for():
    sent = await _run(_both(_complete_stream)["both"], _scope())

    headers = dict(sent[0]["headers"])
    assert headers[CORRELATION_HEADER.lower().encode()] == b"abc-123"


async def test_anything_that_is_not_http_goes_straight_to_the_application():
    seen: list[str] = []

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        seen.append(scope["type"])

    await CorrelationAndAccessLogMiddleware(MetricsMiddleware(app))({"type": "lifespan"}, _receive, lambda m: None)  # type: ignore[arg-type, return-value]

    assert seen == ["lifespan"]
