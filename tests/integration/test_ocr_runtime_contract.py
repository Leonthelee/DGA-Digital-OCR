"""Runtime OpenAPI 3.1 contract verification for selected `ocr` HTTP responses.

Exercises real HTTP requests through FastAPI's `TestClient` (real adapters,
`JobUploadRoute`, `DiskWorkFiles`, `PikepdfInspector`, domain services, and
background workers) and validates the exercised status codes (`202`, `200`,
`401`, `404`, `409`, `413`, `415`, `422`), headers (`Location`, `Cache-Control`,
`Repr-Digest`), media types, and JSON payloads against the resolved schema in
`specs/design/ocr/openapi.yaml` (`403` scope checks are enforced by the BFF per
`specs/design/ocr/security.md`).
"""

import base64
import hashlib
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from urllib.request import url2pathname

import jsonref
import jsonschema
import pytest
import yaml
from fastapi.testclient import TestClient

from src import container
from src.core.settings import get_settings
from src.main import create_app
from tests.fakes.ocr_harness import (
    ConcurrentInMemoryJobs,
    SimulatedOcrEngine,
    SimulatedPdfaValidator,
    SimulatedVirusScanner,
)
from tests.fixtures.ocr import pdfs

pytestmark = pytest.mark.integration

CONTRACT_PATH = Path(__file__).resolve().parents[2] / "specs" / "design" / "ocr" / "openapi.yaml"


def _load_yaml_uri(uri: str) -> Any:
    return yaml.safe_load(Path(url2pathname(urlsplit(uri).path)).read_text(encoding="utf-8"))


def _resolved_contract() -> dict[str, Any]:
    raw = yaml.safe_load(CONTRACT_PATH.read_text(encoding="utf-8"))
    return dict(jsonref.replace_refs(raw, base_uri=CONTRACT_PATH.as_uri(), loader=_load_yaml_uri))


CONTRACT = _resolved_contract()


def _response_spec(path: str, method: str, status: int) -> dict[str, Any]:
    return dict(CONTRACT["paths"][path][method]["responses"][str(status)])


def _validate_json_response(path: str, method: str, status: int, body: Any) -> None:
    spec = _response_spec(path, method, status)
    content = spec.get("content", {})
    schema = (content.get("application/json") or content.get("application/problem+json") or {}).get("schema")
    assert schema is not None, f"Missing JSON schema in contract for {method.upper()} {path} {status}"
    validator = jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker())
    errors = sorted(validator.iter_errors(body), key=lambda err: list(err.path))
    assert not errors, "Contract schema violation(s): " + "; ".join(err.message for err in errors)


def _wire_test_ports(
    monkeypatch: pytest.MonkeyPatch,
    engine_delay: float,
    engine_gate: threading.Event | None = None,
) -> None:
    jobs_repo = ConcurrentInMemoryJobs()
    scanner = SimulatedVirusScanner()
    ocr_engine = SimulatedOcrEngine(delays=(engine_delay,), gate=engine_gate)
    validator = SimulatedPdfaValidator()

    async def _ok_ping() -> None:
        return None

    monkeypatch.setattr(container, "get_job_repository", lambda: jobs_repo)
    monkeypatch.setattr(container, "get_virus_scanner", lambda: scanner)
    monkeypatch.setattr(container, "get_ocr_engine", lambda: ocr_engine)
    monkeypatch.setattr(container, "get_pdfa_validator", lambda: validator)
    monkeypatch.setattr(container, "_ping_registry", _ok_ping)


def _build_client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    engine_delay: float = 0.01,
    engine_gate: threading.Event | None = None,
) -> TestClient:
    monkeypatch.setenv("APP_OCR_WORK_DIR", str(tmp_path / "work"))
    monkeypatch.setenv("APP_OCR_MAX_RUNNING_JOBS", "2")
    monkeypatch.setenv("APP_OCR_POLL_INTERVAL_SECONDS", "0.02")
    monkeypatch.setenv("APP_POSTGRES_URL", "postgresql+asyncpg://stub:stub@localhost:5432/stub")
    monkeypatch.setenv("APP_CLAMAV_ENABLED", "false")
    get_settings.cache_clear()
    _wire_test_ports(monkeypatch, engine_delay=engine_delay, engine_gate=engine_gate)
    return TestClient(create_app())


@pytest.fixture
def contract_client(fresh_container: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    with _build_client(tmp_path, monkeypatch) as http:
        yield http


@pytest.fixture
def scan_pdf(tmp_path: Path) -> tuple[bytes, str]:
    data = pdfs.scan(tmp_path / "scan.pdf", dpi=300).read_bytes()
    return data, hashlib.sha256(data).hexdigest()


def _wait_completed(http: TestClient, headers: dict[str, str], job_id: str) -> dict[str, Any]:
    deadline = time.monotonic() + 10.0
    while time.monotonic() < deadline:
        resp = http.get(f"/ocr/v1/jobs/{job_id}", headers=headers)
        assert resp.status_code == 200
        body = dict(resp.json())
        if body["state"] == "completed":
            return body
        assert body["state"] in {"queued", "running"}, f"Unexpected terminal state: {body}"
        time.sleep(0.03)
    pytest.fail(f"Job {job_id} did not complete within 10s")


@pytest.mark.req("REQ-OCR-001")
def test_create_job_202_matches_job_schema_and_location(
    contract_client: TestClient, auth: Callable[..., dict[str, str]], scan_pdf: tuple[bytes, str]
) -> None:
    pdf_bytes, digest = scan_pdf
    resp = contract_client.post(
        "/ocr/v1/jobs",
        files={"file": ("scan.pdf", pdf_bytes, "application/pdf")},
        data={"hashSha256": digest},
        headers={**auth("ocr.jobs:write"), "Idempotency-Key": str(uuid.uuid4())},
    )
    assert resp.status_code == 202
    assert resp.headers["content-type"].startswith("application/json")
    body = resp.json()
    _validate_json_response("/jobs", "post", 202, body)
    assert resp.headers["Location"] == f"/ocr/v1/jobs/{body['jobId']}"
    assert body["inputHashSha256"] == digest


@pytest.mark.req("REQ-OCR-009")
def test_idempotent_replay_202_and_conflict_409_match_contract(
    contract_client: TestClient, auth: Callable[..., dict[str, str]], scan_pdf: tuple[bytes, str]
) -> None:
    pdf_bytes, digest = scan_pdf
    idem_key = str(uuid.uuid4())
    first = contract_client.post(
        "/ocr/v1/jobs",
        files={"file": ("scan.pdf", pdf_bytes, "application/pdf")},
        data={"hashSha256": digest},
        headers={**auth("ocr.jobs:write"), "Idempotency-Key": idem_key},
    )
    replay = contract_client.post(
        "/ocr/v1/jobs",
        files={"file": ("scan.pdf", pdf_bytes, "application/pdf")},
        data={"hashSha256": digest},
        headers={**auth("ocr.jobs:write"), "Idempotency-Key": idem_key},
    )
    assert first.status_code == 202
    assert replay.status_code == 202
    assert replay.json()["jobId"] == first.json()["jobId"]
    _validate_json_response("/jobs", "post", 202, replay.json())

    conflict = contract_client.post(
        "/ocr/v1/jobs",
        files={"file": ("scan.pdf", pdf_bytes, "application/pdf")},
        data={"hashSha256": "a" * 64},
        headers={**auth("ocr.jobs:write"), "Idempotency-Key": idem_key},
    )
    assert conflict.status_code == 409
    assert conflict.headers["content-type"].startswith("application/problem+json")
    problem = conflict.json()
    _validate_json_response("/jobs", "post", 409, problem)
    assert problem["code"] == "OCR-409-001"


@pytest.mark.req("REQ-OCR-002")
@pytest.mark.req("REQ-OCR-010")
@pytest.mark.req("REQ-OCR-024")
def test_create_job_401_415_422_match_problem_schema(
    contract_client: TestClient, auth: Callable[..., dict[str, str]], scan_pdf: tuple[bytes, str]
) -> None:
    pdf_bytes, digest = scan_pdf

    no_auth = contract_client.post(
        "/ocr/v1/jobs",
        files={"file": ("scan.pdf", pdf_bytes, "application/pdf")},
        data={"hashSha256": digest},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    assert no_auth.status_code == 401
    assert no_auth.headers["content-type"].startswith("application/problem+json")
    _validate_json_response("/jobs", "post", 401, no_auth.json())
    assert no_auth.json()["code"] == "OCR-401-001"

    wrong_media = contract_client.post(
        "/ocr/v1/jobs",
        json={"hashSha256": digest},
        headers={**auth("ocr.jobs:write"), "Idempotency-Key": str(uuid.uuid4())},
    )
    assert wrong_media.status_code == 415
    assert wrong_media.headers["content-type"].startswith("application/problem+json")
    _validate_json_response("/jobs", "post", 415, wrong_media.json())
    assert wrong_media.json()["code"] == "OCR-415-001"

    bad_hash = contract_client.post(
        "/ocr/v1/jobs",
        files={"file": ("scan.pdf", pdf_bytes, "application/pdf")},
        data={"hashSha256": "0" * 64},
        headers={**auth("ocr.jobs:write"), "Idempotency-Key": str(uuid.uuid4())},
    )
    assert bad_hash.status_code == 422
    assert bad_hash.headers["content-type"].startswith("application/problem+json")
    _validate_json_response("/jobs", "post", 422, bad_hash.json())
    assert bad_hash.json()["code"] == "OCR-422-002"


@pytest.mark.req("REQ-OCR-006")
def test_create_job_413_matches_problem_schema(
    fresh_container: None,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    auth: Callable[..., dict[str, str]],
    scan_pdf: tuple[bytes, str],
) -> None:
    pdf_bytes, digest = scan_pdf
    monkeypatch.setenv("APP_OCR_MAX_FILE_BYTES", "64")
    with _build_client(tmp_path, monkeypatch) as small_limit_client:
        too_large = small_limit_client.post(
            "/ocr/v1/jobs",
            files={"file": ("scan.pdf", pdf_bytes, "application/pdf")},
            data={"hashSha256": digest},
            headers={**auth("ocr.jobs:write"), "Idempotency-Key": str(uuid.uuid4())},
        )
    assert too_large.status_code == 413
    assert too_large.headers["content-type"].startswith("application/problem+json")
    _validate_json_response("/jobs", "post", 413, too_large.json())
    assert too_large.json()["code"] == "OCR-413-001"


@pytest.mark.req("REQ-OCR-020")
@pytest.mark.req("REQ-OCR-021")
@pytest.mark.req("REQ-OCR-022")
@pytest.mark.req("REQ-OCR-024")
def test_get_job_200_401_404_match_contract(
    contract_client: TestClient,
    make_token: Callable[..., str],
    scan_pdf: tuple[bytes, str],
) -> None:
    pdf_bytes, digest = scan_pdf
    owner_headers = {"Authorization": f"Bearer {make_token('ocr.jobs:write', 'ocr.jobs:read', subject='owner-1')}"}
    other_headers = {"Authorization": f"Bearer {make_token('ocr.jobs:read', subject='owner-2')}"}

    created = contract_client.post(
        "/ocr/v1/jobs",
        files={"file": ("scan.pdf", pdf_bytes, "application/pdf")},
        data={"hashSha256": digest},
        headers={**owner_headers, "Idempotency-Key": str(uuid.uuid4())},
    )
    assert created.status_code == 202
    job_id = created.json()["jobId"]

    completed = _wait_completed(contract_client, owner_headers, job_id)
    _validate_json_response("/jobs/{jobId}", "get", 200, completed)
    assert completed["outputHashSha256"]
    assert completed["completedAt"]

    poll = contract_client.get(f"/ocr/v1/jobs/{job_id}", headers=owner_headers)
    assert poll.headers.get("Cache-Control") == "no-store"

    no_auth = contract_client.get(f"/ocr/v1/jobs/{job_id}")
    assert no_auth.status_code == 401
    _validate_json_response("/jobs/{jobId}", "get", 401, no_auth.json())

    wrong_owner = contract_client.get(f"/ocr/v1/jobs/{job_id}", headers=other_headers)
    assert wrong_owner.status_code == 404
    assert wrong_owner.headers["content-type"].startswith("application/problem+json")
    _validate_json_response("/jobs/{jobId}", "get", 404, wrong_owner.json())
    assert wrong_owner.json()["code"] == "OCR-404-001"


@pytest.mark.req("REQ-OCR-022")
@pytest.mark.req("REQ-OCR-023")
def test_get_job_result_409_200_404_match_contract(
    fresh_container: None,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    auth: Callable[..., dict[str, str]],
    scan_pdf: tuple[bytes, str],
) -> None:
    pdf_bytes, digest = scan_pdf
    release_engine = threading.Event()
    with _build_client(tmp_path, monkeypatch, engine_delay=0.0, engine_gate=release_engine) as slow_client:
        try:
            created = slow_client.post(
                "/ocr/v1/jobs",
                files={"file": ("scan.pdf", pdf_bytes, "application/pdf")},
                data={"hashSha256": digest},
                headers={**auth("ocr.jobs:write"), "Idempotency-Key": str(uuid.uuid4())},
            )
            assert created.status_code == 202
            job_id = created.json()["jobId"]

            not_ready = slow_client.get(f"/ocr/v1/jobs/{job_id}/results", headers=auth("ocr.jobs:read"))
            assert not_ready.status_code == 409
            assert not_ready.headers["content-type"].startswith("application/problem+json")
            _validate_json_response("/jobs/{jobId}/results", "get", 409, not_ready.json())
            assert not_ready.json()["code"] == "OCR-409-002"

            release_engine.set()
            completed = _wait_completed(slow_client, auth("ocr.jobs:read"), job_id)
            result = slow_client.get(f"/ocr/v1/jobs/{job_id}/results", headers=auth("ocr.jobs:read"))
            assert result.status_code == 200
            assert result.headers["content-type"].startswith("application/pdf")
            assert result.headers.get("Cache-Control") == "no-store"
            expected_b64 = base64.b64encode(hashlib.sha256(result.content).digest()).decode()
            assert result.headers.get("Repr-Digest") == f"sha-256=:{expected_b64}:"
            assert hashlib.sha256(result.content).hexdigest() == completed["outputHashSha256"]

            missing = slow_client.get(f"/ocr/v1/jobs/{uuid.uuid4()}/results", headers=auth("ocr.jobs:read"))
            assert missing.status_code == 404
            _validate_json_response("/jobs/{jobId}/results", "get", 404, missing.json())
            assert missing.json()["code"] == "OCR-404-001"
        finally:
            release_engine.set()
