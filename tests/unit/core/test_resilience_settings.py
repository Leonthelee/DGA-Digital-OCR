import pytest
from pydantic import ValidationError

from src.core.settings import Settings


def test_defaults_match_the_agreed_values():
    resilience = Settings().resilience

    assert resilience.request_deadline_seconds == 55
    assert (resilience.http.connect_timeout_seconds, resilience.http.read_timeout_seconds) == (5, 30)
    assert resilience.http.total_timeout_seconds == 60
    assert (resilience.mongo.connect_timeout_seconds, resilience.mongo.read_timeout_seconds) == (10, 30)
    assert (resilience.postgres.connect_timeout_seconds, resilience.postgres.read_timeout_seconds) == (10, 30)
    assert (resilience.sqlserver.connect_timeout_seconds, resilience.sqlserver.read_timeout_seconds) == (15, 60)
    assert resilience.sqlserver.total_timeout_seconds == 90
    assert resilience.http.retry_max_attempts == 3
    assert resilience.http.retry_initial_wait_seconds == 0.5
    assert resilience.http.retry_wait_multiplier == 2
    assert resilience.http.retry_max_wait_seconds == 30
    assert resilience.http.breaker_failure_threshold == 5
    assert resilience.http.breaker_reset_seconds == 30
    assert resilience.http.max_concurrency == 20
    assert Settings().readiness_timeout_seconds == 5


def test_a_single_dependency_value_is_overridable_by_environment(monkeypatch):
    monkeypatch.setenv("APP_RESILIENCE__SQLSERVER__READ_TIMEOUT_SECONDS", "120")
    monkeypatch.setenv("APP_RESILIENCE__SQLSERVER__TOTAL_TIMEOUT_SECONDS", "150")

    resilience = Settings().resilience

    assert resilience.sqlserver.read_timeout_seconds == 120
    assert resilience.sqlserver.total_timeout_seconds == 150
    # Other values of the same dependency and other dependencies keep their defaults.
    assert resilience.sqlserver.connect_timeout_seconds == 15
    assert resilience.mongo.read_timeout_seconds == 30


def test_request_deadline_is_overridable_by_environment(monkeypatch):
    monkeypatch.setenv("APP_RESILIENCE__REQUEST_DEADLINE_SECONDS", "90")

    assert Settings().resilience.request_deadline_seconds == 90


@pytest.mark.parametrize(
    "name,value",
    [
        ("APP_RESILIENCE__HTTP__READ_TIMEOUT_SECONDS", "0"),
        ("APP_RESILIENCE__HTTP__RETRY_MAX_ATTEMPTS", "0"),
        ("APP_RESILIENCE__MONGO__MAX_CONCURRENCY", "-1"),
        ("APP_RESILIENCE__HTTP__RETRY_WAIT_MULTIPLIER", "0.5"),
    ],
)
def test_invalid_values_stop_the_application_at_startup(monkeypatch, name, value):
    monkeypatch.setenv(name, value)

    with pytest.raises(ValidationError):
        Settings()


def test_total_timeout_cannot_be_smaller_than_connect_timeout(monkeypatch):
    monkeypatch.setenv("APP_RESILIENCE__HTTP__CONNECT_TIMEOUT_SECONDS", "40")
    monkeypatch.setenv("APP_RESILIENCE__HTTP__TOTAL_TIMEOUT_SECONDS", "10")

    with pytest.raises(ValidationError):
        Settings()
