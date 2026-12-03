import pytest

pytestmark = pytest.mark.e2e


def test_metrics_are_exposed_in_prometheus_format(client):
    client.get("/healthz/liveness")

    response = client.get("/metrics")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert "http_requests_total" in response.text
    assert "http_request_duration_seconds_bucket" in response.text


def test_metrics_use_route_templates_not_raw_urls(client):
    client.get("/does-not-exist-12345")

    body = client.get("/metrics").text

    assert "does-not-exist-12345" not in body
    assert 'route="unmatched"' in body
