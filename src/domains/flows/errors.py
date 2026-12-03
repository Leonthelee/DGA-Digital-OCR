"""Error catalog of the flows domain (specs/design/flows/errors.md). Codes are permanent: never reuse or change one."""

from src.core.errors import (
    BadRequestError,
    FieldIssue,
    NotFoundError,
    ProblemError,
    UnavailableError,
    UnprocessableError,
)

ERROR_PREFIX = "FLOW"


class MalformedRequestError(BadRequestError):
    """The body is not valid JSON (FLOW-400-001)."""

    def __init__(self) -> None:
        super().__init__(
            code=f"{ERROR_PREFIX}-400-001", title="Malformed request", detail="The body is not valid JSON."
        )


class RunNotFoundError(NotFoundError):
    """The run does not exist, belongs to someone else, or the job id is not a UUID (FLOW-404-001)."""

    def __init__(self) -> None:
        super().__init__(
            code=f"{ERROR_PREFIX}-404-001",
            title="Run not found",
            detail="The run does not exist or does not belong to you.",
        )


class VersionNotFoundError(NotFoundError):
    """The node or flow version does not exist (FLOW-404-002)."""

    def __init__(self) -> None:
        super().__init__(
            code=f"{ERROR_PREFIX}-404-002", title="Version not found", detail="The version does not exist."
        )


class _ConflictError(ProblemError):
    def __init__(self, *, code: str, title: str, detail: str) -> None:
        super().__init__(status=409, code=code, title=title, detail=detail)


class VersionNotNewerError(_ConflictError):
    """The version is not greater than every existing version (FLOW-409-001)."""

    def __init__(self) -> None:
        super().__init__(
            code=f"{ERROR_PREFIX}-409-001",
            title="Version not newer",
            detail="The version must be greater than every existing version.",
        )


class AuthorCannotDecideError(_ConflictError):
    """The identity deciding is the author of the version (FLOW-409-002)."""

    def __init__(self) -> None:
        super().__init__(
            code=f"{ERROR_PREFIX}-409-002",
            title="Author cannot decide",
            detail="The author of a version cannot decide on it.",
        )


class WrongStateError(_ConflictError):
    """The version is not in the state the decision needs (FLOW-409-003)."""

    def __init__(self) -> None:
        super().__init__(
            code=f"{ERROR_PREFIX}-409-003",
            title="Wrong state",
            detail="The version is not in the state this decision needs.",
        )


class FlowReferencesUnapprovedNodeError(_ConflictError):
    """The flow references a node version that is not approved (FLOW-409-004)."""

    def __init__(self) -> None:
        super().__init__(
            code=f"{ERROR_PREFIX}-409-004",
            title="Node not approved",
            detail="The flow references a node version that is not approved.",
        )


class IdempotencyConflictError(_ConflictError):
    """The Idempotency-Key was already used by this identity with a different body (FLOW-409-005)."""

    def __init__(self) -> None:
        super().__init__(
            code=f"{ERROR_PREFIX}-409-005",
            title="Idempotency key reused",
            detail="This Idempotency-Key was already used with a different body.",
        )


class NodeInUseError(_ConflictError):
    """The node version to retire is referenced by an active flow (FLOW-409-006)."""

    def __init__(self) -> None:
        super().__init__(
            code=f"{ERROR_PREFIX}-409-006",
            title="Node in use",
            detail="The node version is referenced by the active version of a flow.",
        )


class UnsupportedMediaTypeError(ProblemError):
    """The body is not application/json (FLOW-415-001)."""

    def __init__(self) -> None:
        super().__init__(
            status=415,
            code=f"{ERROR_PREFIX}-415-001",
            title="Unsupported media type",
            detail="The body must be application/json.",
        )


class InvalidFieldError(UnprocessableError):
    """A top-level field does not meet the contract, or the Idempotency-Key is missing or not a UUID (FLOW-422-001)."""

    def __init__(self, issues: list[FieldIssue]) -> None:
        super().__init__(code=f"{ERROR_PREFIX}-422-001", title="Invalid request", errors=tuple(issues))


class InvalidParamsError(UnprocessableError):
    """A parameter is unknown, missing, of the wrong type or out of bounds (FLOW-422-002)."""

    def __init__(self, issues: list[FieldIssue]) -> None:
        super().__init__(code=f"{ERROR_PREFIX}-422-002", title="Invalid parameters", errors=tuple(issues))


class InvalidFlowError(UnprocessableError):
    """The flow breaks a composition rule, named in `detail` (FLOW-422-003)."""

    def __init__(self, rule: str) -> None:
        super().__init__(code=f"{ERROR_PREFIX}-422-003", title="Invalid flow", detail=rule)


class WeightsNotFoundError(UnprocessableError):
    """The model store has no weights file with the SHA-256 of the contract (FLOW-422-004)."""

    def __init__(self) -> None:
        super().__init__(
            code=f"{ERROR_PREFIX}-422-004",
            title="Weights not found",
            detail="The model store has no weights file with this SHA-256.",
        )


class RegistryUnavailableError(UnavailableError):
    """The contract registry is unavailable (FLOW-503-001)."""

    def __init__(self, retry_after_seconds: int) -> None:
        super().__init__(
            code=f"{ERROR_PREFIX}-503-001",
            title="Service unavailable",
            detail="The contract registry is not available. Try again later.",
            retry_after_seconds=retry_after_seconds,
        )


# Not HTTP errors: they never reach a client as such.
class NodeFailure(Exception):  # noqa: N818  # the spec's name: an unexpected failure inside a runner, not an error class
    """An unexpected failure inside a runner; the engine records it as a `processingError` reason."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class NoActiveFlowError(Exception):
    """The flow has no active version; the ocr domain answers OCR-503-003."""


class PinnedRunMissingError(Exception):
    """The engine found no run row for a job: an internal inconsistency, never an HTTP error."""
