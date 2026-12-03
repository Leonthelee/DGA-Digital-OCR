import pytest
from fastapi.testclient import TestClient

from src.main import create_app

pytestmark = pytest.mark.integration

TRACE_ID = "4bf92f3577b34da6a3ce929d0e0e4736"
TRACEPARENT = f"00-{TRACE_ID}-00f067aa0ba902b7-01"


def test_trace_comes_from_traceparent():
    response = TestClient(create_app([])).get("/missing", headers={"traceparent": TRACEPARENT})

    assert response.headers["X-Correlation-ID"] == TRACE_ID
    assert response.json()["trace"] == TRACE_ID


def test_explicit_header_wins():
    headers = {"traceparent": TRACEPARENT, "X-Correlation-ID": "abc-123"}

    response = TestClient(create_app([])).get("/missing", headers=headers)

    assert response.headers["X-Correlation-ID"] == "abc-123"
    assert response.json()["trace"] == "abc-123"
