import asyncio

import pytest
from fastapi.testclient import TestClient

from src.main import create_app

pytestmark = pytest.mark.integration


async def _ok() -> None:
    return None


async def _down() -> None:
    raise ConnectionError("secret-host:5432 refused")


async def _hangs() -> None:
    await asyncio.sleep(60)


def _client_with(checks) -> TestClient:
    app = create_app()
    app.state.readiness_checks = checks
    return TestClient(app)


def test_readiness_is_ok_when_all_checks_pass(settings):
    response = _client_with({"postgres": _ok}).get("/healthz/readiness")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "checks": {"postgres": "ok"}}


def test_readiness_is_503_and_hides_error_details_when_a_check_fails(settings):
    response = _client_with({"postgres": _ok, "mongo": _down}).get("/healthz/readiness")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "checks": {"postgres": "ok", "mongo": "failed"}}
    assert "secret-host" not in response.text


def test_readiness_times_out_a_hanging_check(settings, monkeypatch):
    monkeypatch.setenv("APP_READINESS_TIMEOUT_SECONDS", "0.05")
    from src.core.settings import get_settings

    get_settings.cache_clear()
    try:
        response = _client_with({"sqlserver": _hangs}).get("/healthz/readiness")
    finally:
        get_settings.cache_clear()

    assert response.status_code == 503
    assert response.json()["checks"] == {"sqlserver": "failed"}
