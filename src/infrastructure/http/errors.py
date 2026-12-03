"""Global error handlers: every error becomes application/problem+json (RFC 9457).

The error prefix is read from the app that handles the request (`request.app.state.error_prefix`), so each
domain sub-application answers with its own prefix.
"""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.core.errors import ProblemError
from src.core.logging import correlation_id_var, get_logger

_log = get_logger("errors")


def error_prefix(request: Request) -> str:
    return str(request.app.state.error_prefix)


def problem_body(
    *, status: int, code: str, title: str, detail: str | None = None, errors: list[dict[str, str]] | None = None
) -> dict[str, object]:
    """The body of a Problem. Shared by the HTTP responses and by the error line of an NDJSON stream."""
    body: dict[str, object] = {
        "type": "about:blank",
        "title": title,
        "status": status,
        "code": code,
        "trace": correlation_id_var.get(),
    }
    if detail is not None:  # the shared Problem schema types `detail` as a string: absent, never null
        body["detail"] = detail
    if errors:
        body["errors"] = errors
    return body


def _problem(
    *,
    status: int,
    code: str,
    title: str,
    detail: str | None = None,
    errors: list[dict[str, str]] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    body = problem_body(status=status, code=code, title=title, detail=detail, errors=errors)
    # An error is never cached: the same request may succeed a moment later (errors convention).
    return JSONResponse(
        status_code=status,
        content=body,
        media_type="application/problem+json",
        headers={"Cache-Control": "no-store", **(headers or {})},
    )


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ProblemError)
    async def handle_problem(_: Request, exc: ProblemError) -> JSONResponse:
        _log.warning("problem_returned", status=exc.status, code=exc.code)
        issues = [{"field": issue.field, "message": issue.message} for issue in exc.errors]
        headers = dict(exc.headers)
        if exc.retry_after_seconds is not None:
            headers["Retry-After"] = str(exc.retry_after_seconds)
        return _problem(
            status=exc.status, code=exc.code, title=exc.title, detail=exc.detail, errors=issues, headers=headers or None
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        # Only field and message: never echo the rejected input back to the client.
        errors = [{"field": ".".join(str(p) for p in e["loc"]), "message": str(e["msg"])} for e in exc.errors()]
        return _problem(status=422, code=f"{error_prefix(request)}-422-001", title="Invalid request", errors=errors)

    @app.exception_handler(StarletteHTTPException)
    async def handle_http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = f"{error_prefix(request)}-{exc.status_code}-000"
        return _problem(status=exc.status_code, code=code, title=str(exc.detail))

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        _log.error("unhandled_exception", exc_info=exc)  # logged once, here; never returned to the client
        return _problem(status=500, code=f"{error_prefix(request)}-500-001", title="Internal server error")
