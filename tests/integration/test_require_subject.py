from typing import Annotated

import jwt
import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient

from src.infrastructure.http.domain_app import DomainRoute
from src.infrastructure.http.security import identity
from src.main import create_app

pytestmark = pytest.mark.integration


@pytest.fixture
def client() -> TestClient:
    router = APIRouter()

    @router.get("/whoami", operation_id="getWhoami")
    def whoami(subject: Annotated[str, identity("x.y:write")]) -> dict[str, str]:
        return {"subject": subject}

    return TestClient(create_app([DomainRoute(name="tst", error_prefix="TST", router=router)]))


@pytest.mark.req("REQ-OCR-024")
def test_no_token(client):
    response = client.get("/tst/v1/whoami")

    assert response.status_code == 401
    assert response.json()["code"] == "TST-401-001"


@pytest.mark.req("REQ-OCR-024")
def test_garbage_token(client):
    response = client.get("/tst/v1/whoami", headers={"Authorization": "Bearer not-a-jwt"})

    assert response.status_code == 401
    assert response.json()["code"] == "TST-401-001"


@pytest.mark.req("REQ-OCR-024")
def test_token_without_sub(client):
    token = jwt.encode({"scope": "x"}, "test-key-0123456789-0123456789-0123456789", algorithm="HS256")

    response = client.get("/tst/v1/whoami", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401


@pytest.mark.req("REQ-OCR-024")
def test_scope_is_not_checked(client, make_token):
    response = client.get("/tst/v1/whoami", headers={"Authorization": f"Bearer {make_token(subject='user-a')}"})

    assert response.status_code == 200
    assert response.json() == {"subject": "user-a"}


@pytest.mark.req("REQ-OCR-024")
def test_expiry_is_not_checked(client, make_token):
    token = make_token("x.y:write", expires_in=-60)

    assert client.get("/tst/v1/whoami", headers={"Authorization": f"Bearer {token}"}).status_code == 200
