"""Locust load test scenario for DGA-Digital-OCR HTTP API."""

import hashlib
import time
import uuid
from io import BytesIO

import jwt
from locust import HttpUser, between, task
from PIL import Image, ImageDraw, ImageFont

_SIGNING_KEY = "loadtest-signing-key-32-bytes-minimum"


def build_scan_pdf() -> tuple[bytes, str]:
    """Generate a valid 300-DPI grayscale Letter scanned PDF in memory."""
    dpi = 300
    width, height = int(8.5 * dpi), int(11.0 * dpi)
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=50)
    draw.text((dpi, dpi), "DIRECCION GENERAL DE AGUAS - LOAD TEST", fill="black", font=font)
    gray = image.convert("L")
    buf = BytesIO()
    gray.save(buf, "PDF", resolution=dpi)
    data = buf.getvalue()
    return data, hashlib.sha256(data).hexdigest()


PDF_BYTES, PDF_SHA256 = build_scan_pdf()


class OcrLoadUser(HttpUser):
    wait_time = between(0.2, 0.8)

    def on_start(self) -> None:
        self.subject = f"locust-user-{uuid.uuid4().hex[:8]}"
        self.token = jwt.encode(
            {"sub": self.subject, "scope": "ocr.jobs:write ocr.jobs:read"},
            _SIGNING_KEY,
            algorithm="HS256",
        )
        self.auth_headers = {"Authorization": f"Bearer {self.token}"}

    def _submit_job(self, idem_key: str, name: str) -> str | None:
        with self.client.post(
            "/ocr/v1/jobs",
            files={"file": ("scan.pdf", PDF_BYTES, "application/pdf")},
            data={"hashSha256": PDF_SHA256},
            headers={**self.auth_headers, "Idempotency-Key": idem_key},
            name=name,
            catch_response=True,
        ) as resp:
            if resp.status_code != 202:
                resp.failure(f"POST /jobs expected 202, got {resp.status_code}: {resp.text[:200]}")
                return None
            job_id = resp.json().get("jobId")
            if not job_id:
                resp.failure("Missing jobId in 202 response")
                return None
            return str(job_id)

    def _poll_until_done(self, job_id: str) -> str | None:
        deadline = time.monotonic() + 60.0
        while time.monotonic() < deadline:
            with self.client.get(
                f"/ocr/v1/jobs/{job_id}",
                headers=self.auth_headers,
                name="GET /ocr/v1/jobs/[jobId]",
                catch_response=True,
            ) as poll_resp:
                if poll_resp.status_code != 200:
                    poll_resp.failure(f"GET job expected 200, got {poll_resp.status_code}")
                    return None
                body = poll_resp.json()
                state = body.get("state")
                if state == "completed":
                    output_hash = body.get("outputHashSha256")
                    if not isinstance(output_hash, str) or not output_hash:
                        poll_resp.failure("Completed job response missing non-empty outputHashSha256")
                        return None
                    return output_hash
                if state in {"rejected", "failed"}:
                    poll_resp.failure(f"Job ended in {state}: {body.get('reasons')}")
                    return None
            time.sleep(0.25)
        self.environment.events.request.fire(
            request_type="POLL",
            name="GET /ocr/v1/jobs/[jobId] (timeout)",
            response_time=60000.0,
            response_length=0,
            exception=TimeoutError(f"Job {job_id} did not complete in 60s"),
        )
        return None

    def _download_and_verify(self, job_id: str, expected_hash: str) -> None:
        with self.client.get(
            f"/ocr/v1/jobs/{job_id}/results",
            headers=self.auth_headers,
            name="GET /ocr/v1/jobs/[jobId]/results",
            catch_response=True,
        ) as dl_resp:
            if dl_resp.status_code != 200:
                dl_resp.failure(f"GET results expected 200, got {dl_resp.status_code}")
            elif not dl_resp.headers.get("content-type", "").startswith("application/pdf"):
                dl_resp.failure(f"Unexpected content-type: {dl_resp.headers.get('content-type')}")
            elif not dl_resp.headers.get("Repr-Digest"):
                dl_resp.failure("Missing Repr-Digest header")
            elif hashlib.sha256(dl_resp.content).hexdigest() != expected_hash:
                dl_resp.failure("Downloaded PDF SHA-256 mismatch")

    @task(5)
    def submit_poll_and_download(self) -> None:
        job_id = self._submit_job(str(uuid.uuid4()), "POST /ocr/v1/jobs")
        if job_id is None:
            return
        output_hash = self._poll_until_done(job_id)
        if output_hash is not None:
            self._download_and_verify(job_id, output_hash)

    @task(2)
    def idempotent_replay(self) -> None:
        idem_key = str(uuid.uuid4())
        first_id = self._submit_job(idem_key, "POST /ocr/v1/jobs (idempotent)")
        if first_id is None:
            return
        with self.client.post(
            "/ocr/v1/jobs",
            files={"file": ("scan.pdf", PDF_BYTES, "application/pdf")},
            data={"hashSha256": PDF_SHA256},
            headers={**self.auth_headers, "Idempotency-Key": idem_key},
            name="POST /ocr/v1/jobs (idempotent replay)",
            catch_response=True,
        ) as replay:
            if replay.status_code != 202:
                replay.failure(f"Replay POST expected 202, got {replay.status_code}")
            elif replay.json().get("jobId") != first_id:
                replay.failure("Idempotency replay returned a different jobId")

    @task(1)
    def guard_validation_paths(self) -> None:
        with self.client.post(
            "/ocr/v1/jobs",
            files={"file": ("scan.pdf", PDF_BYTES, "application/pdf")},
            data={"hashSha256": "0" * 64},
            headers={**self.auth_headers, "Idempotency-Key": str(uuid.uuid4())},
            name="POST /ocr/v1/jobs (422 bad hash)",
            catch_response=True,
        ) as resp:
            if resp.status_code == 422:
                resp.success()
            else:
                resp.failure(f"Expected 422 for bad hash, got {resp.status_code}")

        with self.client.post(
            "/ocr/v1/jobs",
            files={"file": ("scan.pdf", PDF_BYTES, "application/pdf")},
            data={"hashSha256": PDF_SHA256},
            headers={"Idempotency-Key": str(uuid.uuid4())},
            name="POST /ocr/v1/jobs (401 no auth)",
            catch_response=True,
        ) as resp:
            if resp.status_code == 401:
                resp.success()
            else:
                resp.failure(f"Expected 401 without auth, got {resp.status_code}")

    @task(1)
    def readiness_probe(self) -> None:
        with self.client.get(
            "/ocr/v1/healthz/readiness",
            name="GET /ocr/v1/healthz/readiness",
            catch_response=True,
        ) as resp:
            if resp.status_code != 200:
                resp.failure(f"Readiness expected 200, got {resp.status_code}")
