"""The HTTP adapter with its services fed by in-memory ports: statuses, bodies, headers and Problem codes."""

import base64
import hashlib
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src import container
from src.domains.ocr.errors import RegistryUnavailableError
from src.domains.ocr.models import JobState, Reason, ReasonCode, ReceivedPdf
from src.domains.ocr.services.create_ocr_job import CreateOcrJob
from src.domains.ocr.services.get_ocr_job import GetOcrJob
from src.domains.ocr.services.get_ocr_job_result import GetOcrJobResult
from src.main import create_app
from tests.unit.domains.ocr.fakes import (
    JOB_ID,
    Clock,
    FakeInspector,
    FakeScanner,
    InMemoryJobs,
    MemoryFiles,
    job,
    limits,
)

pytestmark = pytest.mark.integration

PDF = b"%PDF-1.7 a scanned page"
KEY = "0b8f8a0e-6a1c-4b8e-9d5d-3f0f2b7c9a11"
WRITE, READ = "ocr.jobs:write", "ocr.jobs:read"


class DiskBackedFiles(MemoryFiles):
    """Memory for inputs; the output path points at a real file so the result can be streamed."""

    def __init__(self, folder: Path) -> None:
        super().__init__()
        self.folder = folder

    def output_path(self, job_id: str) -> Path:
        return self.folder / f"{job_id}.pdf"


class Ports:
    def __init__(self, folder: Path) -> None:
        self.jobs = InMemoryJobs()
        self.files = DiskBackedFiles(folder)
        self.inspector = FakeInspector(ReceivedPdf(page_count=2, is_encrypted=False, is_signed=False))
        self.scanner = FakeScanner()


@pytest.fixture
def ports(tmp_path: Path) -> Ports:
    return Ports(tmp_path)


@pytest.fixture
def client(ports: Ports, fresh_container: None) -> Iterator[TestClient]:
    app = create_app()
    sub_app = app.state.domain_apps["ocr"]
    get_job = GetOcrJob(jobs=ports.jobs)
    sub_app.dependency_overrides[container.get_create_ocr_job] = lambda: CreateOcrJob(
        jobs=ports.jobs,
        files=ports.files,
        inspector=ports.inspector,
        scanner=ports.scanner,
        limits=limits(max_file_bytes=10_000),
        clock=Clock(),
        new_job_id=lambda: JOB_ID,
        wake_workers=lambda: None,
    )
    sub_app.dependency_overrides[container.get_get_ocr_job] = lambda: get_job
    sub_app.dependency_overrides[container.get_get_ocr_job_result] = lambda: GetOcrJobResult(
        get_job=get_job, files=ports.files
    )
    yield TestClient(app, raise_server_exceptions=False)


def post_job(
    client: TestClient,
    headers: dict[str, str],
    *,
    data: bytes = PDF,
    fields: dict[str, str] | None = None,
    key: str | None = KEY,
):
    form = {"hashSha256": hashlib.sha256(data).hexdigest(), **(fields or {})}
    extra = {"Idempotency-Key": key} if key else {}
    return client.post(
        "/ocr/v1/jobs", files={"file": ("scan.pdf", data, "application/pdf")}, data=form, headers={**headers, **extra}
    )


def assert_problem(response, status: int, code: str) -> None:
    assert response.status_code == status
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert (body["status"], body["code"]) == (status, code)
    assert {"type", "title", "trace"} <= set(body)


@pytest.mark.req("REQ-OCR-001")
def test_creating_a_job_answers_202_with_the_job_and_its_location(client, auth) -> None:
    response = post_job(client, auth(WRITE), fields={"fineDetail": "true"})
    assert response.status_code == 202
    assert response.headers["Location"] == f"/ocr/v1/jobs/{JOB_ID}"
    body = response.json()
    assert body["jobId"] == JOB_ID
    assert (body["state"], body["fineDetail"], body["pageCount"]) == ("queued", True, 2)
    assert body["inputHashSha256"] == hashlib.sha256(PDF).hexdigest()
    assert (body["reasons"], body["pagesWithoutImage"], body["language"]) == ([], [], "spa")


@pytest.mark.req("REQ-OCR-009")
def test_repeating_the_request_with_its_key_answers_the_same_job(client, auth, ports) -> None:
    first = post_job(client, auth(WRITE))
    again = post_job(client, auth(WRITE))
    assert (first.status_code, again.status_code) == (202, 202)
    assert again.json()["jobId"] == first.json()["jobId"]
    assert len(ports.jobs.jobs) == 1


@pytest.mark.req("REQ-OCR-009")
def test_the_same_key_with_another_file_is_409_001(client, auth) -> None:
    post_job(client, auth(WRITE))
    assert_problem(post_job(client, auth(WRITE), data=b"%PDF other"), 409, "OCR-409-001")


@pytest.mark.req("REQ-OCR-010")
@pytest.mark.parametrize(
    ("fields", "key", "pointer"),
    [
        ({"hashSha256": "abc"}, KEY, "/hashSha256"),
        ({"fineDetail": "maybe"}, KEY, "/fineDetail"),
        ({}, None, "/Idempotency-Key"),
        ({}, "not-a-uuid", "/Idempotency-Key"),
    ],
)
def test_an_invalid_field_is_422_001_with_its_pointer(client, auth, fields, key, pointer) -> None:
    response = post_job(client, auth(WRITE), fields=fields, key=key)
    assert_problem(response, 422, "OCR-422-001")
    assert pointer in [issue["field"] for issue in response.json()["errors"]]
    assert "maybe" not in response.text and "not-a-uuid" not in response.text


@pytest.mark.req("REQ-OCR-010")
def test_a_missing_file_is_422_001(client, auth) -> None:
    response = client.post(
        "/ocr/v1/jobs",
        data={"hashSha256": "a" * 64},
        files={"other": ("x.txt", b"x", "text/plain")},
        headers={**auth(WRITE), "Idempotency-Key": KEY},
    )
    assert_problem(response, 422, "OCR-422-001")
    assert "/file" in [issue["field"] for issue in response.json()["errors"]]


@pytest.mark.req("REQ-OCR-002")
def test_a_wrong_hash_is_422_002(client, auth) -> None:
    response = post_job(client, auth(WRITE), fields={"hashSha256": "0" * 64})
    assert_problem(response, 422, "OCR-422-002")


@pytest.mark.req("REQ-OCR-003")
@pytest.mark.req("REQ-OCR-004")
@pytest.mark.req("REQ-OCR-005")
@pytest.mark.req("REQ-OCR-007")
@pytest.mark.parametrize(
    ("received", "code"),
    [
        (ReceivedPdf(0, False, False), "OCR-422-003"),
        (ReceivedPdf(1, True, False), "OCR-422-004"),
        (ReceivedPdf(1, False, True), "OCR-422-005"),
        (ReceivedPdf(11, False, False), "OCR-422-006"),
    ],
)
def test_a_pdf_that_cannot_be_processed_is_refused_with_its_code(client, auth, ports, received, code) -> None:
    ports.inspector.received = received
    assert_problem(post_job(client, auth(WRITE)), 422, code)
    assert ports.jobs.jobs == {}


@pytest.mark.req("REQ-OCR-008")
def test_malware_is_422_007_and_a_missing_antivirus_is_503_001_with_retry_after(client, auth, ports) -> None:
    from src.domains.ocr.errors import MalwareFoundError, ScannerUnavailableError

    ports.scanner.error_for = {"input.pdf": MalwareFoundError()}
    assert_problem(post_job(client, auth(WRITE)), 422, "OCR-422-007")
    ports.scanner.error_for = {"input.pdf": ScannerUnavailableError()}
    unavailable = post_job(client, auth(WRITE))
    assert_problem(unavailable, 503, "OCR-503-001")
    assert unavailable.headers["Retry-After"] == "7"


def test_an_unavailable_registry_is_503_002(client, auth, ports) -> None:
    async def broken(*_: object) -> None:
        raise RegistryUnavailableError(7)

    ports.jobs.get = broken  # type: ignore[method-assign]
    assert_problem(client.get(f"/ocr/v1/jobs/{JOB_ID}", headers=auth(READ)), 503, "OCR-503-002")


@pytest.mark.req("REQ-OCR-006")
def test_a_file_over_the_limit_while_streaming_is_413(client, auth) -> None:
    assert_problem(post_job(client, auth(WRITE), data=b"%PDF" + b"x" * 10_001), 413, "OCR-413-001")


@pytest.mark.req("REQ-OCR-020")
@pytest.mark.req("REQ-OCR-021")
def test_the_owner_reads_a_completed_job_with_its_hashes_and_engine(client, auth, ports) -> None:
    done = job(
        state=JobState.COMPLETED,
        output_hash_sha256="b" * 64,
        engine="ocrmypdf 17 / tesseract 5",
        has_result=True,
        pages_without_image=(3,),
    )
    ports.jobs.jobs[JOB_ID] = replace(done, completed_at=done.created_at)
    response = client.get(f"/ocr/v1/jobs/{JOB_ID}", headers=auth(READ))
    assert response.status_code == 200
    body = response.json()
    assert (body["state"], body["outputHashSha256"], body["engine"]) == (
        "completed",
        "b" * 64,
        "ocrmypdf 17 / tesseract 5",
    )
    assert (body["pagesWithoutImage"], body["completedAt"]) == ([3], "2026-12-03T12:00:00Z")


@pytest.mark.req("REQ-OCR-021")
def test_a_rejected_job_reports_its_reasons_and_pages(client, auth, ports) -> None:
    ports.jobs.jobs[JOB_ID] = job(
        state=JobState.REJECTED,
        reasons=(Reason(ReasonCode.RESOLUTION_BELOW_MINIMUM, (1, 4)), Reason(ReasonCode.UNSUPPORTED_COLOR_MODE, (2,))),
    )
    body = client.get(f"/ocr/v1/jobs/{JOB_ID}", headers=auth(READ)).json()
    assert body["reasons"] == [
        {"code": "resolutionBelowMinimum", "pages": [1, 4]},
        {"code": "unsupportedColorMode", "pages": [2]},
    ]


@pytest.mark.req("REQ-OCR-022")
@pytest.mark.parametrize("path", [f"/ocr/v1/jobs/{JOB_ID}", "/ocr/v1/jobs/not-a-uuid", f"/ocr/v1/jobs/{KEY}"])
def test_someone_elses_an_invalid_or_a_missing_job_is_404_001(client, make_token, ports, path) -> None:
    ports.jobs.jobs[JOB_ID] = job()
    stranger = {"Authorization": f"Bearer {make_token(READ, subject='user-2')}"}
    assert_problem(client.get(path, headers=stranger), 404, "OCR-404-001")
    assert_problem(client.get(f"{path}/results", headers=stranger), 404, "OCR-404-001")


@pytest.mark.req("REQ-OCR-023")
def test_the_result_is_the_pdf_with_its_digest(client, auth, ports) -> None:
    output = b"%PDF-1.7 with text layer"
    ports.files.output_path(JOB_ID).write_bytes(output)
    sha = hashlib.sha256(output).hexdigest()
    ports.jobs.jobs[JOB_ID] = job(state=JobState.COMPLETED, output_hash_sha256=sha, has_result=True)
    response = client.get(f"/ocr/v1/jobs/{JOB_ID}/results", headers=auth(READ))
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content == output
    assert response.headers["Repr-Digest"] == f"sha-256=:{base64.b64encode(hashlib.sha256(output).digest()).decode()}:"


@pytest.mark.req("REQ-OCR-023")
def test_the_result_of_a_job_that_did_not_complete_is_409_002(client, auth, ports) -> None:
    ports.jobs.jobs[JOB_ID] = job(state=JobState.RUNNING)
    assert_problem(client.get(f"/ocr/v1/jobs/{JOB_ID}/results", headers=auth(READ)), 409, "OCR-409-002")


@pytest.mark.req("REQ-OCR-024")
@pytest.mark.parametrize(
    ("method", "path"), [("get", f"/ocr/v1/jobs/{JOB_ID}"), ("get", f"/ocr/v1/jobs/{JOB_ID}/results")]
)
def test_reads_without_a_token_are_401_001(client, method, path) -> None:
    assert_problem(client.request(method, path), 401, "OCR-401-001")


@pytest.mark.req("REQ-OCR-024")
def test_a_token_without_sub_is_401_001(client) -> None:
    import jwt

    token = jwt.encode({"scope": READ}, "test-key-0123456789-0123456789-0123456789", algorithm="HS256")
    assert_problem(
        client.get(f"/ocr/v1/jobs/{JOB_ID}", headers={"Authorization": f"Bearer {token}"}), 401, "OCR-401-001"
    )
