"""Guard of every flows route: identity first, then the media type, then the contract errors of the body."""

from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.core.errors import FieldIssue
from src.domains.flows.errors import InvalidFieldError, MalformedRequestError, UnsupportedMediaTypeError
from src.infrastructure.http.security import subject_from_header

_HTTP_BAD_REQUEST = 400
_JSON_SYNTAX = "json_invalid"
_BODY_LOCATION = "body"


def _pointer(location: tuple[Any, ...]) -> str:
    """`("body", "branches", "normalized", 0)` becomes `/branches/normalized/0`; headers and paths keep their name."""
    parts = [str(part) for part in location[1:]] if location and location[0] == _BODY_LOCATION else [str(location[-1])]
    return "/" + "/".join(parts)


def _issues(exc: RequestValidationError) -> list[FieldIssue]:
    """One issue per invalid field, as a JSON Pointer. The rejected value is never echoed (REQ-FLOW-002)."""
    return [FieldIssue(_pointer(tuple(error["loc"])), str(error["msg"])) for error in exc.errors()]


class JsonBodyRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        original = super().get_route_handler()

        async def handler(request: Request) -> Response:
            subject_from_header(request)  # 401 first, before the body is read (REQ-FLOW-016)
            if request.method == "POST" and not request.headers.get("content-type", "").lower().startswith(
                "application/json"
            ):
                raise UnsupportedMediaTypeError()
            try:
                return await original(request)
            except RequestValidationError as exc:
                if any(error.get("type") == _JSON_SYNTAX for error in exc.errors()):
                    raise MalformedRequestError() from exc
                raise InvalidFieldError(_issues(exc)) from exc
            except StarletteHTTPException as exc:
                if exc.status_code == _HTTP_BAD_REQUEST:
                    raise MalformedRequestError() from exc
                raise

        return handler
