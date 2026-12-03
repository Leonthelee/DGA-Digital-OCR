"""Problem responses: shape, field issues, Retry-After and the fixed 500."""

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient

from src.core.errors import FieldIssue, RangeNotSatisfiableError, UnavailableError, UnprocessableError
from src.infrastructure.http.domain_app import DomainRoute
from src.main import create_app

pytestmark = pytest.mark.integration


def _client() -> TestClient:
    router = APIRouter()

    @router.get("/invalid", operation_id="listInvalidThings")
    def invalid() -> None:
        raise UnprocessableError(code="TST-422-001", title="Invalid request", errors=(FieldIssue("/a", "bad"),))

    @router.get("/unavailable", operation_id="listUnavailableThings")
    def unavailable() -> None:
        raise UnavailableError(code="TST-503-001", title="Unavailable", retry_after_seconds=10)

    @router.get("/range", operation_id="listRangeThings")
    def out_of_range() -> None:
        raise RangeNotSatisfiableError(
            code="TST-416-001", title="Range", headers={"Content-Range": "bytes */5"}, retry_after_seconds=7
        )

    @router.get("/broken", operation_id="listBrokenThings")
    def broken() -> None:
        raise RuntimeError("secret driver text")

    app = create_app([DomainRoute(name="tst", error_prefix="TST", router=router)])
    return TestClient(app, raise_server_exceptions=False)


def test_problem_json_shape():
    response = _client().get("/tst/v1/invalid")

    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert {"type", "title", "status", "code", "trace"} <= set(body)
    assert body["errors"] == [{"field": "/a", "message": "bad"}]


def test_retry_after_header():
    response = _client().get("/tst/v1/unavailable")

    assert response.status_code == 503
    assert response.headers["Retry-After"] == "10"


def test_an_error_carries_its_own_headers_next_to_the_others():
    response = _client().get("/tst/v1/range")

    assert response.status_code == 416
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.headers["Content-Range"] == "bytes */5"
    assert response.headers["Retry-After"] == "7"
    assert response.headers["Cache-Control"] == "no-store"


def test_no_envelope():
    body = _client().get("/tst/v1/invalid").json()

    assert "message" not in body
    assert "data" not in body


def test_unhandled_error_is_fixed():
    response = _client().get("/tst/v1/broken")

    assert response.status_code == 500
    body = response.json()
    assert body["code"].endswith("-500-001")
    assert "secret driver text" not in response.text
    assert body["trace"]
