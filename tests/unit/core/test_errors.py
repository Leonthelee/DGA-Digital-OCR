import pytest

from src.core.errors import (
    BadGatewayError,
    BadRequestError,
    FieldIssue,
    InternalError,
    RangeNotSatisfiableError,
    UnavailableError,
    UnprocessableError,
)


@pytest.mark.parametrize(
    ("error_class", "status"),
    [
        (BadRequestError, 400),
        (UnprocessableError, 422),
        (InternalError, 500),
        (BadGatewayError, 502),
        (UnavailableError, 503),
    ],
)
def test_status_classes(error_class, status):
    assert error_class(code="X-000-001", title="t").status == status


def test_carries_issues_and_retry_after():
    error = UnavailableError(code="X-503-001", title="t", retry_after_seconds=10)

    assert error.retry_after_seconds == 10
    assert error.errors == ()
    assert UnprocessableError(code="X-422-001", title="t", errors=(FieldIssue("/a", "bad"),)).errors == (
        FieldIssue("/a", "bad"),
    )


def test_an_error_can_carry_headers():
    error = UnprocessableError(code="X-422-001", title="t", headers={"X-One": "1"})

    assert error.headers == {"X-One": "1"}
    assert UnprocessableError(code="X-422-001", title="t").headers == {}


def test_range_not_satisfiable_is_a_416():
    assert RangeNotSatisfiableError(code="X-416-001", title="t").status == 416
