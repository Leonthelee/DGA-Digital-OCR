"""Every operation of the ocr contract end to end, against the running stack (real OCR, ClamAV and Postgres)."""

import base64
import hashlib
import time
import uuid
from collections.abc import Callable
from io import BytesIO
from pathlib import Path

import httpx
import pikepdf
import pytest

from tests.fixtures.ocr import pdfs

pytestmark = pytest.mark.e2e

WRITE, READ = "ocr.jobs:write", "ocr.jobs:read"
FINAL_STATES = {"completed", "rejected", "failed"}
# The standard antivirus test file, kept encoded so no scanner on a developer's machine quarantines this source file.
EICAR = base64.b64decode("WDVPIVAlQEFQWzRcUFpYNTQoUF4pN0NDKTd9JEVJQ0FSLVNUQU5EQVJELUFOVElWSVJVUy1URVNULUZJTEUhJEgrSCo=")


@pytest.fixture
def headers(make_token: Callable[..., str]) -> Callable[..., dict[str, str]]:
    def _headers(*scopes: str, subject: str = "e2e-owner") -> dict[str, str]:
        return {"Authorization": f"Bearer {make_token(*scopes, subject=subject)}"}

    return _headers


def submit(client: httpx.Client, auth: dict[str, str], data: bytes, **form: str) -> httpx.Response:
    return client.post(
        "/ocr/v1/jobs",
        files={"file": ("scan.pdf", data, "application/pdf")},
        data={"hashSha256": hashlib.sha256(data).hexdigest(), **form},
        headers={**auth, "Idempotency-Key": str(uuid.uuid4())},
    )


def wait_for_end(client: httpx.Client, auth: dict[str, str], job_id: str, seconds: float = 180) -> dict:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        body = client.get(f"/ocr/v1/jobs/{job_id}", headers=auth).json()
        if body["state"] in FINAL_STATES:
            return body
        time.sleep(1)
    pytest.fail(f"job {job_id} did not end in {seconds} s")


def problem_code(response: httpx.Response) -> tuple[int, str]:
    return response.status_code, response.json()["code"]


@pytest.mark.req("REQ-OCR-001")
@pytest.mark.req("REQ-OCR-015")
@pytest.mark.req("REQ-OCR-018")
@pytest.mark.req("REQ-OCR-020")
@pytest.mark.req("REQ-OCR-023")
def test_a_good_scan_ends_as_a_searchable_pdfa_with_its_digest(client, headers, tmp_path: Path) -> None:
    scan = pdfs.scan(tmp_path / "scan.pdf", dpi=300, table=True).read_bytes()
    created = submit(client, headers(WRITE), scan)
    assert created.status_code == 202
    job_id = created.json()["jobId"]
    assert created.headers["Location"] == f"/ocr/v1/jobs/{job_id}"

    done = wait_for_end(client, headers(READ), job_id)
    assert done["state"] == "completed", done
    assert done["inputHashSha256"] == hashlib.sha256(scan).hexdigest()
    assert done["engine"].startswith("ocrmypdf")

    result = client.get(f"/ocr/v1/jobs/{job_id}/results", headers=headers(READ))
    assert result.status_code == 200
    assert result.headers["content-type"] == "application/pdf"
    assert hashlib.sha256(result.content).hexdigest() == done["outputHashSha256"]
    digest = base64.b64encode(hashlib.sha256(result.content).digest()).decode()
    assert result.headers["Repr-Digest"] == f"sha-256=:{digest}:"
    with pikepdf.open(BytesIO(result.content)) as pdf, pdf.open_metadata() as meta:
        assert (meta.get("pdfaid:part"), meta.get("pdfaid:conformance")) == ("2", "B")
        fonts = pdf.pages[0].obj.Resources.get("/Font") or {}
        assert fonts or "/XObject" in pdf.pages[0].obj.Resources  # the text layer is on the page


@pytest.mark.req("REQ-OCR-011")
@pytest.mark.req("REQ-OCR-012")
@pytest.mark.req("REQ-OCR-021")
@pytest.mark.parametrize(
    ("options", "code"),
    [({"dpi": 200}, "resolutionBelowMinimum"), ({"dpi": 300, "mode": "1"}, "unsupportedColorMode")],
    ids=["200-dpi", "1-bit"],
)
def test_a_scan_that_fails_the_procedure_is_rejected_with_its_reason(client, headers, tmp_path, options, code) -> None:
    scan = pdfs.scan(tmp_path / "scan.pdf", **options).read_bytes()
    job_id = submit(client, headers(WRITE), scan).json()["jobId"]
    ended = wait_for_end(client, headers(READ), job_id)
    assert ended["state"] == "rejected"
    assert {"code": code, "pages": [1]} in ended["reasons"]
    result = client.get(f"/ocr/v1/jobs/{job_id}/results", headers=headers(READ))
    assert problem_code(result) == (409, "OCR-409-002")


@pytest.mark.req("REQ-OCR-009")
def test_repeating_a_request_with_its_key_returns_the_same_job_and_another_file_is_409(client, headers, tmp_path):
    scan = pdfs.scan(tmp_path / "scan.pdf", dpi=150).read_bytes()
    key = {"Idempotency-Key": str(uuid.uuid4())}
    form = {"hashSha256": hashlib.sha256(scan).hexdigest()}
    files = {"file": ("scan.pdf", scan, "application/pdf")}
    first = client.post("/ocr/v1/jobs", files=files, data=form, headers={**headers(WRITE), **key})
    again = client.post("/ocr/v1/jobs", files=files, data=form, headers={**headers(WRITE), **key})
    assert again.json()["jobId"] == first.json()["jobId"]
    other = b"%PDF-1.4 other"
    conflict = client.post(
        "/ocr/v1/jobs",
        files={"file": ("o.pdf", other, "application/pdf")},
        data={"hashSha256": hashlib.sha256(other).hexdigest()},
        headers={**headers(WRITE), **key},
    )
    assert problem_code(conflict) == (409, "OCR-409-001")


@pytest.mark.req("REQ-OCR-002")
@pytest.mark.req("REQ-OCR-003")
@pytest.mark.req("REQ-OCR-004")
@pytest.mark.req("REQ-OCR-005")
@pytest.mark.req("REQ-OCR-008")
def test_files_that_cannot_be_processed_are_refused_with_their_codes(client, headers, tmp_path) -> None:
    scan_path = pdfs.scan(tmp_path / "scan.pdf", dpi=100)
    cases = {
        "OCR-422-003": pdfs.corrupt(tmp_path / "corrupt.pdf").read_bytes(),
        "OCR-422-004": pdfs.encrypted(tmp_path / "locked.pdf", scan_path).read_bytes(),
        "OCR-422-005": pdfs.signed(tmp_path / "signed.pdf", scan_path).read_bytes(),
        "OCR-422-007": EICAR,
    }
    for code, data in cases.items():
        assert problem_code(submit(client, headers(WRITE), data)) == (422, code), code
    wrong_hash = submit(client, headers(WRITE), scan_path.read_bytes(), hashSha256="0" * 64)
    assert problem_code(wrong_hash) == (422, "OCR-422-002")


@pytest.mark.req("REQ-OCR-010")
def test_an_invalid_request_is_422_001_and_a_non_multipart_body_is_415(client, headers) -> None:
    invalid = client.post(
        "/ocr/v1/jobs",
        files={"file": ("a.pdf", b"%PDF", "application/pdf")},
        data={"hashSha256": "not-a-hash"},
        headers={**headers(WRITE), "Idempotency-Key": str(uuid.uuid4())},
    )
    assert problem_code(invalid) == (422, "OCR-422-001")
    json_body = client.post("/ocr/v1/jobs", json={}, headers=headers(WRITE))
    assert problem_code(json_body) == (415, "OCR-415-001")


@pytest.mark.req("REQ-OCR-022")
@pytest.mark.req("REQ-OCR-024")
def test_only_the_owner_sees_a_job_and_a_request_without_token_is_401(client, headers, tmp_path) -> None:
    job_id = submit(client, headers(WRITE), pdfs.scan(tmp_path / "s.pdf", dpi=150).read_bytes()).json()["jobId"]
    stranger = headers(READ, subject="e2e-stranger")
    assert problem_code(client.get(f"/ocr/v1/jobs/{job_id}", headers=stranger)) == (404, "OCR-404-001")
    assert problem_code(client.get(f"/ocr/v1/jobs/{job_id}/results", headers=stranger)) == (404, "OCR-404-001")
    assert problem_code(client.get(f"/ocr/v1/jobs/{job_id}")) == (401, "OCR-401-001")
    assert problem_code(client.get("/ocr/v1/jobs/not-a-uuid", headers=headers(READ))) == (404, "OCR-404-001")
