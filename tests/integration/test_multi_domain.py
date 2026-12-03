"""A repository can hold one or several domains: each is mounted at /<name>/v1 as its own application."""

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient

from src.infrastructure.http.domain_app import DomainRoute
from src.infrastructure.http.security import scopes
from src.main import create_app

pytestmark = pytest.mark.integration


def _domain(name: str, error_prefix: str, path: str) -> DomainRoute:
    router = APIRouter()

    @router.get(path, operation_id=f"list{name.title()}Things", dependencies=[scopes(f"{name}.things:read")])
    def list_things() -> dict[str, str]:
        return {"domain": name}

    return DomainRoute(name=name, error_prefix=error_prefix, router=router)


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app([_domain("alpha", "ALP", "/things"), _domain("beta", "BET", "/items")]))


def test_each_domain_has_its_own_openapi_document_and_swagger(client):
    alpha = client.get("/alpha/v1/openapi.json").json()
    beta = client.get("/beta/v1/openapi.json").json()

    assert "/things" in alpha["paths"] and "/items" not in alpha["paths"]
    assert "/items" in beta["paths"] and "/things" not in beta["paths"]
    assert client.get("/alpha/v1/docs").status_code == 200
    assert client.get("/beta/v1/docs").status_code == 200


def test_domains_are_served_under_their_own_prefix(client, auth):
    assert client.get("/alpha/v1/things", headers=auth("alpha.things:read")).json() == {"domain": "alpha"}
    assert client.get("/beta/v1/items", headers=auth("beta.things:read")).json() == {"domain": "beta"}
    assert client.get("/alpha/v1/items", headers=auth("alpha.things:read")).status_code == 404


def test_each_domain_answers_errors_with_its_own_prefix(client):
    assert client.get("/alpha/v1/things").json()["code"] == "ALP-401-001"
    assert client.get("/beta/v1/items").json()["code"] == "BET-401-001"
    assert client.get("/alpha/v1/missing").json()["code"] == "ALP-404-000"
    assert client.get("/beta/v1/missing").json()["code"] == "BET-404-000"


def test_errors_outside_any_domain_use_the_service_prefix(client, settings):
    assert client.get("/missing").json()["code"] == f"{settings.error_prefix}-404-000"


def test_health_is_available_at_the_root_and_under_each_domain(client):
    for path in ("/healthz/liveness", "/alpha/v1/healthz/liveness", "/beta/v1/healthz/liveness"):
        assert client.get(path).status_code == 200


def test_metrics_label_routes_with_their_domain_prefix(client, auth):
    client.get("/alpha/v1/things", headers=auth("alpha.things:read"))

    body = client.get("/metrics").text

    assert 'route="/alpha/v1/things"' in body


@pytest.mark.parametrize("name", ["water-rights", "waterRights", "water_rights", "Water", "v1x1"])
def test_a_domain_name_must_be_one_lowercase_word(name):
    with pytest.raises(ValueError, match="one lowercase word"):
        DomainRoute(name=name, error_prefix="ABC", router=APIRouter())


@pytest.mark.parametrize("prefix", ["a", "abc", "TOOLONG", "AB-C"])
def test_an_error_prefix_must_be_two_to_five_uppercase_letters(prefix):
    with pytest.raises(ValueError, match="uppercase letters"):
        DomainRoute(name="alpha", error_prefix=prefix, router=APIRouter())


def test_names_and_error_prefixes_must_be_unique_across_domains():
    with pytest.raises(ValueError, match="repeated: alpha"):
        create_app([_domain("alpha", "ALP", "/things"), _domain("alpha", "BET", "/items")])
    with pytest.raises(ValueError, match="repeated: ALP"):
        create_app([_domain("alpha", "ALP", "/things"), _domain("beta", "ALP", "/items")])


def test_a_repository_with_no_domains_still_serves_health_and_metrics():
    client = TestClient(create_app([]))

    assert client.get("/healthz/liveness").status_code == 200
    assert client.get("/metrics").status_code == 200
