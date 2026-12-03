"""Error catalog of the ocr domain (specs/design/ocr/errors.md). Codes are permanent: never reuse or change one."""

from src.core.errors import (
    BadRequestError,
    FieldIssue,
    NotFoundError,
    ProblemError,
    UnavailableError,
    UnprocessableError,
)

ERROR_PREFIX = "OCR"


class MalformedRequestError(BadRequestError):
    """The multipart body could not be parsed (OCR-400-001)."""

    def __init__(self) -> None:
        super().__init__(code=f"{ERROR_PREFIX}-400-001", title="Malformed request")


class JobNotFoundError(NotFoundError):
    """The job does not exist, expired, belongs to someone else, or its result was deleted (OCR-404-001)."""

    def __init__(self) -> None:
        super().__init__(
            code=f"{ERROR_PREFIX}-404-001",
            title="Job not found",
            detail="The job does not exist, has expired or does not belong to you.",
        )


class IdempotencyConflictError(ProblemError):
    """The Idempotency-Key was already used by this identity for a different file (OCR-409-001)."""

    def __init__(self) -> None:
        super().__init__(
            status=409,
            code=f"{ERROR_PREFIX}-409-001",
            title="Idempotency key reused",
            detail="This Idempotency-Key was already used with a different hashSha256.",
        )


class ResultNotReadyError(ProblemError):
    """The result was asked for a job that is not completed (OCR-409-002)."""

    def __init__(self) -> None:
        super().__init__(
            status=409,
            code=f"{ERROR_PREFIX}-409-002",
            title="Result not available",
            detail="The job has not completed, so it has no result.",
        )


class FileTooLargeError(ProblemError):
    """The file is larger than the maximum (OCR-413-001)."""

    def __init__(self, max_bytes: int) -> None:
        super().__init__(
            status=413,
            code=f"{ERROR_PREFIX}-413-001",
            title="File too large",
            detail=f"The file exceeds the maximum of {max_bytes} bytes.",
        )


class UnsupportedMediaTypeError(ProblemError):
    """The body is not multipart/form-data (OCR-415-001)."""

    def __init__(self) -> None:
        super().__init__(
            status=415,
            code=f"{ERROR_PREFIX}-415-001",
            title="Unsupported media type",
            detail="The body must be multipart/form-data.",
        )


class InvalidFieldError(UnprocessableError):
    """A field does not meet the contract (OCR-422-001)."""

    def __init__(self, issues: tuple[FieldIssue, ...]) -> None:
        super().__init__(code=f"{ERROR_PREFIX}-422-001", title="Invalid request", errors=issues)


class HashMismatchError(UnprocessableError):
    """The hash does not match the received content (OCR-422-002)."""

    def __init__(self) -> None:
        super().__init__(
            code=f"{ERROR_PREFIX}-422-002",
            title="Hash mismatch",
            detail="The SHA-256 of the received file does not match hashSha256.",
        )


class InvalidPdfError(UnprocessableError):
    """The file is not a PDF that can be parsed, or it has no pages (OCR-422-003)."""

    def __init__(self) -> None:
        super().__init__(
            code=f"{ERROR_PREFIX}-422-003",
            title="Not a valid PDF",
            detail="The file is not a PDF that can be read, or it has no pages.",
        )


class EncryptedPdfError(UnprocessableError):
    """The PDF is encrypted or protected by a password (OCR-422-004)."""

    def __init__(self) -> None:
        super().__init__(
            code=f"{ERROR_PREFIX}-422-004",
            title="Encrypted PDF",
            detail="The PDF is encrypted or protected by a password.",
        )


class SignedPdfError(UnprocessableError):
    """The PDF already carries a digital signature; OCR would invalidate it (OCR-422-005)."""

    def __init__(self) -> None:
        super().__init__(
            code=f"{ERROR_PREFIX}-422-005",
            title="Signed PDF",
            detail="The PDF already carries a digital signature. OCR must be applied before signing.",
        )


class TooManyPagesError(UnprocessableError):
    """The PDF has more pages than allowed (OCR-422-006)."""

    def __init__(self, max_pages: int) -> None:
        super().__init__(
            code=f"{ERROR_PREFIX}-422-006",
            title="Too many pages",
            detail=f"The PDF has more than {max_pages} pages.",
        )


class MalwareDetectedError(UnprocessableError):
    """The antivirus found malware in the file (OCR-422-007)."""

    def __init__(self) -> None:
        super().__init__(
            code=f"{ERROR_PREFIX}-422-007",
            title="Malware detected",
            detail="The antivirus rejected the file.",
        )


class AntivirusUnavailableError(UnavailableError):
    """The antivirus is disabled, unreachable or failing: the file is not processed (OCR-503-001)."""

    def __init__(self, retry_after_seconds: int) -> None:
        super().__init__(
            code=f"{ERROR_PREFIX}-503-001",
            title="Antivirus unavailable",
            detail="The file could not be scanned for malware. Try again later.",
            retry_after_seconds=retry_after_seconds,
        )


class RegistryUnavailableError(UnavailableError):
    """The job registry is unavailable (OCR-503-002)."""

    def __init__(self, retry_after_seconds: int) -> None:
        super().__init__(
            code=f"{ERROR_PREFIX}-503-002",
            title="Service unavailable",
            detail="The job registry is not available. Try again later.",
            retry_after_seconds=retry_after_seconds,
        )


# Raised by the ports while a job runs. They never reach HTTP: the job ends with a reason instead.
class ScannerUnavailableError(Exception):
    """The antivirus could not scan."""


class MalwareFoundError(Exception):
    """The antivirus flagged the scanned file."""


class OcrEngineError(Exception):
    """The OCR engine stopped with an error."""


class PdfaConversionError(Exception):
    """The OCR engine could not produce a valid PDF/A."""


class UnreadablePdfError(Exception):
    """The file is not a PDF that can be parsed."""
