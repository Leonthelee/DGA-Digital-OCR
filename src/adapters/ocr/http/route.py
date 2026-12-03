"""Guard of `POST /jobs`: what must happen before or around the parsing of the multipart body."""

from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import Message

from src.core.errors import FieldIssue
from src.core.settings import get_settings
from src.domains.ocr.errors import (
    FileTooLargeError,
    InvalidFieldError,
    MalformedRequestError,
    UnsupportedMediaTypeError,
)
from src.infrastructure.http.security import subject_from_header

FORM_OVERHEAD_BYTES = 65_536  # room for the form fields and the multipart framing, on top of the file
_HTTP_BAD_REQUEST = 400


def _check_declared_size(request: Request, limit: int, max_file_bytes: int) -> None:
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > limit:
        raise FileTooLargeError(max_file_bytes)  # refused before reading a byte (REQ-OCR-006)


def _counted(request: Request, limit: int, max_file_bytes: int) -> Request:
    """The same request, but reading stops as soon as the body passes `limit` (chunked bodies have no length)."""
    receive = request.receive
    received = 0

    async def counting_receive() -> Message:
        nonlocal received
        message = await receive()
        if message["type"] == "http.request":
            received += len(message.get("body", b""))
            if received > limit:
                raise FileTooLargeError(max_file_bytes)
        return message

    return Request(request.scope, counting_receive)


def _issues(exc: RequestValidationError) -> tuple[FieldIssue, ...]:
    """One issue per invalid field, as a JSON Pointer. The rejected value is never echoed (REQ-OCR-010)."""
    return tuple(FieldIssue(f"/{error['loc'][-1]}", str(error["msg"])) for error in exc.errors())


class JobUploadRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        original = super().get_route_handler()

        async def handler(request: Request) -> Response:
            subject_from_header(request)  # 401 first, before anything is read (REQ-OCR-024)
            if not request.headers.get("content-type", "").lower().startswith("multipart/form-data"):
                raise UnsupportedMediaTypeError()
            max_file_bytes = get_settings().ocr_max_file_bytes
            limit = max_file_bytes + FORM_OVERHEAD_BYTES
            _check_declared_size(request, limit, max_file_bytes)
            try:
                return await original(_counted(request, limit, max_file_bytes))
            except RequestValidationError as exc:
                raise InvalidFieldError(_issues(exc)) from exc
            except StarletteHTTPException as exc:
                if isinstance(exc.__cause__, FileTooLargeError):
                    raise exc.__cause__ from None  # FastAPI wraps a failure while parsing the body in a 400
                if exc.status_code == _HTTP_BAD_REQUEST:
                    raise MalformedRequestError() from exc
                raise

        return handler
