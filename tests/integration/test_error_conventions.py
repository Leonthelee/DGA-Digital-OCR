"""Conventions of the errors and of the published OpenAPI: no-store, 401 before the body, codes in the catalog."""

import re
from pathlib import Path

import pytest
import yaml
from fastapi import APIRouter
from fastapi.testclient import TestClient

from src.core.errors import FieldIssue, UnavailableError, UnprocessableError
from src.domains.ocr import errors as ocr_errors
from src.infrastructure.http.domain_app import DomainRoute
from src.main import DOMAINS, create_app

pytestmark = pytest.mark.integration

ROOT = Path(__file__).resolve().parents[2]
CONTRACT = ROOT / "specs" / "design" / "ocr" / "openapi.yaml"
PREFIX = "/ocr/v1"
SCOPE = "ocr.jobs:write"
MULTIPART = {"Content-Type": "multipart/form-data; boundary=zzz"}
BROKEN_BODY = b"--zzz\r\nthis is not a multipart body"


def _tst_client() -> TestClient:
    router = APIRouter()

    @router.get("/invalid", operation_id="listInvalidThings")
    def invalid() -> None:
        raise UnprocessableError(code="TST-422-001", title="Invalid request", errors=(FieldIssue("/a", "bad"),))

    @router.get("/unavailable", operation_id="listUnavailableThings")
    def unavailable() -> None:
        raise UnavailableError(code="TST-503-001", title="Unavailable", retry_after_seconds=10)

    @router.get("/broken", operation_id="listBrokenThings")
    def broken() -> None:
        raise RuntimeError("secret driver text")

    app = create_app([DomainRoute(name="tst", error_prefix="TST", router=router)])
    return TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize(
    ("method", "path", "status"),
    [
        ("GET", "/tst/v1/invalid", 422),
        ("GET", "/tst/v1/unavailable", 503),
        ("GET", "/tst/v1/broken", 500),
        ("GET", "/tst/v1/does-not-exist", 404),
        ("POST", "/tst/v1/invalid", 405),
    ],
)
def test_every_error_is_never_cached(method, path, status):
    response = _tst_client().request(method, path)

    assert response.status_code == status
    assert response.headers["Cache-Control"] == "no-store"
    assert "secret driver text" not in response.text


def test_no_store_does_not_replace_retry_after():
    response = _tst_client().get("/tst/v1/unavailable")

    assert response.headers["Retry-After"] == "10"
    assert response.headers["Cache-Control"] == "no-store"


@pytest.fixture
def small_limit(fresh_container, monkeypatch, tmp_path):
    monkeypatch.setenv("APP_OCR_WORK_DIR", str(tmp_path))
    monkeypatch.setenv("APP_OCR_MAX_FILE_BYTES", "1000")


def _post(client: TestClient, *, headers: dict[str, str], body: bytes, content_type: dict[str, str] = MULTIPART):
    return client.post(f"{PREFIX}/jobs", content=body, headers={**content_type, **headers})


@pytest.mark.req("REQ-OCR-024")
def test_a_body_that_cannot_be_parsed_is_answered_401_without_a_token(small_limit):
    response = _post(TestClient(create_app()), headers={}, body=BROKEN_BODY)

    assert (response.status_code, response.json()["code"]) == (401, "OCR-401-001")


@pytest.mark.req("REQ-OCR-010")
def test_a_body_that_cannot_be_parsed_is_400_with_a_token(small_limit, auth):
    response = _post(TestClient(create_app()), headers=auth(SCOPE), body=BROKEN_BODY)

    assert (response.status_code, response.json()["code"]) == (400, "OCR-400-001")


@pytest.mark.req("REQ-OCR-024")
def test_a_body_that_is_too_big_is_answered_401_without_a_token(small_limit):
    response = _post(TestClient(create_app()), headers={}, body=b"x" * 80_000)

    assert (response.status_code, response.json()["code"]) == (401, "OCR-401-001")


@pytest.mark.req("REQ-OCR-006")
def test_a_body_that_is_too_big_is_refused_with_413_before_it_is_read(small_limit, auth):
    response = _post(TestClient(create_app()), headers=auth(SCOPE), body=b"x" * 80_000)

    assert (response.status_code, response.json()["code"]) == (413, "OCR-413-001")


@pytest.mark.req("REQ-OCR-010")
def test_a_body_that_is_not_multipart_is_415(small_limit, auth):
    response = _post(
        TestClient(create_app()), headers=auth(SCOPE), body=b"{}", content_type={"Content-Type": "application/json"}
    )

    assert (response.status_code, response.json()["code"]) == (415, "OCR-415-001")


@pytest.mark.req("REQ-OCR-024")
@pytest.mark.parametrize("header", ["", "Bearer", "Bearer ", "Basic abc", "Bearer not-a-jwt"])
def test_an_unreadable_authorization_header_is_401(small_limit, header):
    headers = {"Authorization": header} if header else {}
    response = _post(TestClient(create_app()), headers=headers, body=BROKEN_BODY)

    assert (response.status_code, response.json()["code"]) == (401, "OCR-401-001")


# ---- the published OpenAPI document ------------------------------------------------------------------------------
def test_the_published_openapi_has_the_title_and_version_of_the_contract():
    contract = yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))
    published = create_app().state.domain_apps["ocr"].openapi()

    assert published["info"]["title"] == contract["info"]["title"]
    assert published["info"]["version"] == contract["info"]["version"]


def test_the_published_openapi_has_no_operation_outside_the_contract():
    contract = yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))
    published = create_app().state.domain_apps["ocr"].openapi()

    assert set(published["paths"]) == set(contract["paths"])


# ---- the error catalog ------------------------------------------------------------------------------------------
def _pending_error_codes() -> set[str]:
    path = ROOT / "specs" / "implementation" / "in_progress.yaml"
    if not path.is_file():
        return set()
    return set((yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("error_codes") or ())


def _catalog_codes() -> set[str]:
    text = (ROOT / "specs" / "design" / "ocr" / "errors.md").read_text(encoding="utf-8")
    return set(re.findall(r"(OCR-\d{3}-\d{3})", text))


def test_every_code_the_service_can_emit_is_in_the_catalog():
    source = Path(ocr_errors.__file__).read_text("utf-8")
    emitted = {f"OCR-{code}" for code in re.findall(r'f"\{ERROR_PREFIX\}-(\d{3}-\d{3})"', source)}
    emitted |= {"OCR-401-001", "OCR-404-000", "OCR-405-000", "OCR-500-001"}  # security, route, method, fallback

    pending = _pending_error_codes()  # emitted by a later task (specs/implementation/in_progress.yaml)
    assert emitted <= _catalog_codes(), sorted(emitted - _catalog_codes())
    assert _catalog_codes() - pending <= emitted, sorted(_catalog_codes() - pending - emitted)
    assert not emitted & pending, f"emitted now, remove from in_progress.yaml: {sorted(emitted & pending)}"


def test_unknown_route_and_method_answer_with_the_documented_generic_codes(small_limit, auth):
    client = TestClient(create_app())

    unknown = client.get(f"{PREFIX}/nothing", headers=auth(SCOPE))
    method = client.delete(f"{PREFIX}/jobs", headers=auth(SCOPE))

    assert (unknown.status_code, unknown.json()["code"]) == (404, "OCR-404-000")
    assert (method.status_code, method.json()["code"]) == (405, "OCR-405-000")
    assert DOMAINS[0].error_prefix == "OCR"
