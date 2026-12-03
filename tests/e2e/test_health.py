import pytest

pytestmark = pytest.mark.e2e


def test_liveness_is_public(client):
    response = client.get("/healthz/liveness")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_is_public_and_checks_the_work_folder_and_the_registry(client):
    response = client.get("/healthz/readiness")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "checks": {"work_folder": "ok", "job_registry": "ok"}}
