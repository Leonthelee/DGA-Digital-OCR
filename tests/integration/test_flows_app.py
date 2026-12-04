"""The flows domain mounted in the whole application: docs, health, generic errors and its error catalog."""

import re
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.domains.flows import errors as flow_errors
from src.main import DOMAINS, create_app

pytestmark = pytest.mark.integration

ROOT = Path(__file__).resolve().parents[2]
PREFIX = "/flows/v1"


@pytest.fixture
def client(fresh_container: None) -> TestClient:
    return TestClient(create_app(), raise_server_exceptions=False)


def test_the_domain_is_registered_with_its_own_documents(client: TestClient) -> None:
    assert [domain.name for domain in DOMAINS] == ["ocr", "flows"]
    assert client.get(f"{PREFIX}/docs").status_code == 200
    document = client.get(f"{PREFIX}/openapi.json").json()
    assert (document["info"]["title"], document["info"]["version"]) == ("Flows API", "1.0.0")
    assert client.get(f"{PREFIX}/healthz/liveness").status_code == 200


def test_unknown_route_and_method_answer_the_generic_codes(
    client: TestClient, auth: Callable[..., dict[str, str]]
) -> None:
    unknown = client.get(f"{PREFIX}/nothing", headers=auth("flows.contracts:read"))
    method = client.delete(f"{PREFIX}/nodes", headers=auth("flows.contracts:read"))
    assert (unknown.status_code, unknown.json()["code"]) == (404, "FLOW-404-000")
    assert (method.status_code, method.json()["code"]) == (405, "FLOW-405-000")


@pytest.mark.req("REQ-FLOW-016")
def test_a_protected_route_needs_an_identity_through_the_whole_app(client: TestClient) -> None:
    response = client.get(f"{PREFIX}/nodes")
    assert (response.status_code, response.json()["code"]) == (401, "FLOW-401-001")


def _catalog_codes() -> set[str]:
    text = (ROOT / "specs" / "design" / "flows" / "errors.md").read_text(encoding="utf-8")
    return set(re.findall(r"(FLOW-\d{3}-\d{3})", text))


def test_every_code_the_domain_can_emit_is_in_the_catalog() -> None:
    source = Path(flow_errors.__file__).read_text("utf-8")
    emitted = {f"FLOW-{code}" for code in re.findall(r'f"\{ERROR_PREFIX\}-(\d{3}-\d{3})"', source)}
    emitted |= {"FLOW-401-001", "FLOW-404-000", "FLOW-405-000", "FLOW-500-001"}  # security, route, method, fallback

    assert emitted == _catalog_codes(), sorted(emitted ^ _catalog_codes())
