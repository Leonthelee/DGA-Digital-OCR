import pytest

from src.infrastructure.http.middleware import trace_id_from_traceparent


def test_valid_traceparent():
    value = "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"

    assert trace_id_from_traceparent(value) == "4bf92f3577b34da6a3ce929d0e0e4736"


@pytest.mark.parametrize("value", [None, "", "garbage", "00-" + "0" * 32 + "-00f067aa0ba902b7-01"])
def test_malformed_or_absent_traceparent(value):
    assert trace_id_from_traceparent(value) is None
