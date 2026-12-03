import pytest

from src.core.errors import FieldIssue, ProblemError
from src.domains.flows import errors

CASES: list[tuple[ProblemError, int, str]] = [
    (errors.MalformedRequestError(), 400, "FLOW-400-001"),
    (errors.VersionNotNewerError(), 409, "FLOW-409-001"),
    (errors.AuthorCannotDecideError(), 409, "FLOW-409-002"),
    (errors.WrongStateError(), 409, "FLOW-409-003"),
    (errors.FlowReferencesUnapprovedNodeError(), 409, "FLOW-409-004"),
    (errors.IdempotencyConflictError(), 409, "FLOW-409-005"),
    (errors.NodeInUseError(), 409, "FLOW-409-006"),
    (errors.UnsupportedMediaTypeError(), 415, "FLOW-415-001"),
    (errors.InvalidFieldError([FieldIssue("/version", "invalid")]), 422, "FLOW-422-001"),
    (errors.InvalidParamsError([FieldIssue("/params/dpi", "out of bounds")]), 422, "FLOW-422-002"),
    (errors.InvalidFlowError("tail must be imageFingerprint, pdfaValidate, antivirusScan"), 422, "FLOW-422-003"),
    (errors.WeightsNotFoundError(), 422, "FLOW-422-004"),
    (errors.RegistryUnavailableError(10), 503, "FLOW-503-001"),
]


@pytest.mark.parametrize(("error", "status", "code"), CASES, ids=[c[2] for c in CASES])
def test_every_catalog_error_has_its_status_and_code(error: ProblemError, status: int, code: str) -> None:
    assert (error.status, error.code) == (status, code)
    assert error.title


@pytest.mark.req("REQ-FLOW-015")
@pytest.mark.parametrize(
    ("error", "code"),
    [(errors.RunNotFoundError(), "FLOW-404-001"), (errors.VersionNotFoundError(), "FLOW-404-002")],
)
def test_not_found_errors(error: ProblemError, code: str) -> None:
    assert (error.status, error.code) == (404, code)


def test_the_registry_unavailable_error_carries_retry_after() -> None:
    assert errors.RegistryUnavailableError(7).retry_after_seconds == 7


def test_field_errors_carry_their_issues() -> None:
    issue = FieldIssue("/params/dpi", "out of bounds")
    assert errors.InvalidParamsError([issue]).errors == (issue,)
    assert errors.InvalidFlowError("rule 5").detail == "rule 5"


def test_node_failure_carries_its_code() -> None:
    assert errors.NodeFailure("processingError").code == "processingError"
