"""Application errors. The HTTP adapter translates them to application/problem+json (RFC 9457)."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import ClassVar


@dataclass(frozen=True, slots=True)
class FieldIssue:
    """One invalid field of a 422. `field` is a JSON Pointer such as `/filename`."""

    field: str
    message: str


class ProblemError(Exception):
    """Error with a permanent code `{DOMAIN}-{HTTP}-{sequence}` (e.g. TER-404-001)."""

    def __init__(
        self,
        *,
        status: int,
        code: str,
        title: str,
        detail: str | None = None,
        errors: tuple[FieldIssue, ...] = (),
        retry_after_seconds: int | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        super().__init__(title)
        self.status = status
        self.code = code
        self.title = title
        self.detail = detail
        self.errors = errors
        self.retry_after_seconds = retry_after_seconds
        self.headers: dict[str, str] = dict(headers or {})  # headers of the answer besides `Retry-After`


class NotFoundError(ProblemError):
    def __init__(self, *, code: str, title: str, detail: str | None = None) -> None:
        super().__init__(status=404, code=code, title=title, detail=detail)


class UnauthorizedError(ProblemError):
    def __init__(self, *, code: str, title: str, detail: str | None = None) -> None:
        super().__init__(status=401, code=code, title=title, detail=detail)


class ForbiddenError(ProblemError):
    def __init__(self, *, code: str, title: str, detail: str | None = None) -> None:
        super().__init__(status=403, code=code, title=title, detail=detail)


class _FixedStatusError(ProblemError):
    STATUS: ClassVar[int]

    def __init__(
        self,
        *,
        code: str,
        title: str,
        detail: str | None = None,
        errors: tuple[FieldIssue, ...] = (),
        retry_after_seconds: int | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        super().__init__(
            status=self.STATUS,
            code=code,
            title=title,
            detail=detail,
            errors=errors,
            retry_after_seconds=retry_after_seconds,
            headers=headers,
        )


class BadRequestError(_FixedStatusError):
    STATUS = 400


class RangeNotSatisfiableError(_FixedStatusError):
    STATUS = 416


class UnprocessableError(_FixedStatusError):
    STATUS = 422


class InternalError(_FixedStatusError):
    STATUS = 500


class BadGatewayError(_FixedStatusError):
    STATUS = 502


class UnavailableError(_FixedStatusError):
    STATUS = 503
