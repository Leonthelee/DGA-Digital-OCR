import pytest

from src.core.errors import FieldIssue, ProblemError
from src.domains.ocr import errors

CASES: list[tuple[ProblemError, int, str]] = [
    (errors.MalformedRequestError(), 400, "OCR-400-001"),
    (errors.JobNotFoundError(), 404, "OCR-404-001"),
    (errors.IdempotencyConflictError(), 409, "OCR-409-001"),
    (errors.ResultNotReadyError(), 409, "OCR-409-002"),
    (errors.FileTooLargeError(10), 413, "OCR-413-001"),
    (errors.UnsupportedMediaTypeError(), 415, "OCR-415-001"),
    (errors.InvalidFieldError((FieldIssue("/file", "required"),)), 422, "OCR-422-001"),
    (errors.HashMismatchError(), 422, "OCR-422-002"),
    (errors.InvalidPdfError(), 422, "OCR-422-003"),
    (errors.EncryptedPdfError(), 422, "OCR-422-004"),
    (errors.SignedPdfError(), 422, "OCR-422-005"),
    (errors.TooManyPagesError(5), 422, "OCR-422-006"),
    (errors.MalwareDetectedError(), 422, "OCR-422-007"),
    (errors.AntivirusUnavailableError(10), 503, "OCR-503-001"),
    (errors.RegistryUnavailableError(10), 503, "OCR-503-002"),
]


@pytest.mark.parametrize(("error", "status", "code"), CASES, ids=[c[2] for c in CASES])
def test_every_catalog_error_has_its_status_and_code(error: ProblemError, status: int, code: str) -> None:
    assert (error.status, error.code) == (status, code)
    assert error.title


def test_unavailable_errors_tell_when_to_retry() -> None:
    assert errors.AntivirusUnavailableError(7).retry_after_seconds == 7
    assert errors.RegistryUnavailableError(9).retry_after_seconds == 9
