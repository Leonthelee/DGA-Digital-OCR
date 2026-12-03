"""In-memory doubles of the ocr ports, shared by the service unit tests (testing.md, rule 9: real repetition)."""

import hashlib
from collections import Counter
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

from src.domains.ocr.errors import FileTooLargeError
from src.domains.ocr.models import (
    JobOutcome,
    JobState,
    OcrJob,
    OcrLimits,
    PageFacts,
    Reason,
    ReasonCode,
    ReceivedPdf,
    StoredFile,
)

START = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
JOB_ID = "6f1c2a52-3c1d-4d55-9e3a-2b2c1d0e9f10"


def limits(**changes: object) -> OcrLimits:
    base = OcrLimits(
        max_file_bytes=1000,
        max_pages=10,
        job_timeout_seconds=5,
        result_ttl_seconds=3600,
        idempotency_ttl_seconds=3600,
        retry_after_seconds=7,
        language="spa",
    )
    return replace(base, **changes)  # type: ignore[arg-type]  # test helper: keyword overrides of the dataclass


class Clock:
    def __init__(self, now: datetime = START) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


async def stream(data: bytes) -> AsyncIterator[bytes]:
    yield data


def job(**changes: object) -> OcrJob:
    base = OcrJob(
        job_id=JOB_ID,
        owner="user-1",
        state=JobState.QUEUED,
        fine_detail=False,
        input_hash_sha256=sha256(b"%PDF"),
        created_at=START,
        updated_at=START,
        language="spa",
        page_count=1,
    )
    return replace(base, **changes)  # type: ignore[arg-type]  # test helper: keyword overrides of the dataclass


class InMemoryJobs:
    def __init__(self, *jobs: OcrJob) -> None:
        self.jobs: dict[str, OcrJob] = {j.job_id: j for j in jobs}
        self.finished: list[tuple[str, JobOutcome]] = []

    async def add(self, job: OcrJob) -> None:
        self.jobs[job.job_id] = job

    async def get(self, job_id: str) -> OcrJob | None:
        return self.jobs.get(job_id)

    async def find_by_idempotency_key(self, owner: str, key: str, since: datetime) -> OcrJob | None:
        found = [j for j in self.jobs.values() if j.owner == owner and j.idempotency_key == key]
        return next((j for j in found if j.created_at >= since), None)

    async def claim_next(self, now: datetime) -> OcrJob | None:
        queued = sorted((j for j in self.jobs.values() if j.state is JobState.QUEUED), key=lambda j: j.created_at)
        if not queued:
            return None
        claimed = replace(queued[0], state=JobState.RUNNING, updated_at=now)
        self.jobs[claimed.job_id] = claimed
        return claimed

    async def finish(self, job_id: str, outcome: JobOutcome) -> None:
        self.finished.append((job_id, outcome))
        self.jobs[job_id] = replace(
            self.jobs[job_id],
            state=outcome.state,
            reasons=outcome.reasons,
            pages_without_image=outcome.pages_without_image,
            output_hash_sha256=outcome.output_hash_sha256,
            engine=outcome.engine,
            completed_at=outcome.ended_at,
            has_result=outcome.has_result,
        )

    async def fail_unfinished(self, now: datetime, created_before: datetime) -> list[OcrJob]:
        unfinished = [
            j
            for j in self.jobs.values()
            if j.state in (JobState.QUEUED, JobState.RUNNING) and j.created_at < created_before
        ]
        outcome = JobOutcome(JobState.FAILED, now, reasons=(Reason(ReasonCode.PROCESSING_ERROR),))
        for j in unfinished:
            await self.finish(j.job_id, outcome)
        return unfinished

    async def ended_with_result_before(self, moment: datetime) -> list[str]:
        return [
            j.job_id
            for j in self.jobs.values()
            if j.has_result and j.completed_at is not None and j.completed_at < moment
        ]

    async def mark_result_deleted(self, job_id: str, now: datetime) -> None:
        self.jobs[job_id] = replace(self.jobs[job_id], has_result=False, updated_at=now)

    async def forget_idempotency_keys_before(self, moment: datetime) -> int:
        old = [j for j in self.jobs.values() if j.idempotency_key and j.created_at < moment]
        for j in old:
            self.jobs[j.job_id] = replace(j, idempotency_key=None)
        return len(old)


class MemoryFiles:
    def __init__(self) -> None:
        self.files: dict[Path, bytes] = {}
        self.cleared = False

    async def store_input(self, job_id: str, content: AsyncIterator[bytes], max_bytes: int) -> StoredFile:
        data = b"".join([block async for block in content])
        if len(data) > max_bytes:
            raise FileTooLargeError(max_bytes)
        self.files[self.input_path(job_id)] = data
        return StoredFile(sha256=sha256(data), size_bytes=len(data))

    def input_path(self, job_id: str) -> Path:
        return Path("work") / job_id / "input.pdf"

    def output_path(self, job_id: str) -> Path:
        return Path("work") / job_id / "output.pdf"

    async def hash_of(self, path: Path) -> str:
        return sha256(self.files[path])

    async def delete_input(self, job_id: str) -> None:
        self.files.pop(self.input_path(job_id), None)

    async def delete_job(self, job_id: str) -> None:
        for path in (self.input_path(job_id), self.output_path(job_id)):
            self.files.pop(path, None)

    async def clear_all(self) -> None:
        self.files.clear()
        self.cleared = True


class FakeInspector:
    def __init__(
        self,
        received: ReceivedPdf | Exception | None = None,
        pages: tuple[PageFacts, ...] = (),
        output_fingerprints: tuple[Counter[str], ...] | None = None,
    ) -> None:
        self.received = received or ReceivedPdf(page_count=1, is_encrypted=False, is_signed=False)
        self.pages = pages
        self.output_fingerprints = output_fingerprints
        self.inspected: list[Path] = []

    async def inspect_received(self, path: Path) -> ReceivedPdf:
        self.inspected.append(path)
        if isinstance(self.received, Exception):
            raise self.received
        return self.received

    async def inspect_pages(self, path: Path) -> tuple[PageFacts, ...]:
        return self.pages

    async def image_fingerprints(self, path: Path) -> tuple[Counter[str], ...]:
        if path.name == "output.pdf" and self.output_fingerprints is not None:
            return self.output_fingerprints
        return tuple(Counter({f"image-of-page-{p.number}": 1}) for p in self.pages)


class FakeEngine:
    def __init__(self, files: MemoryFiles, error: Exception | None = None, delay: float = 0) -> None:
        self.files = files
        self.error = error
        self.delay = delay

    async def run(self, source: Path, target: Path) -> str:
        if self.delay:
            import asyncio  # noqa: PLC0415  # only the slow variant needs it

            await asyncio.sleep(self.delay)
        if self.error is not None:
            raise self.error
        self.files.files[target] = self.files.files[source] + b"%text-layer"
        return "ocrmypdf 17 / tesseract 5"


class FakeValidator:
    def __init__(self, valid: bool = True) -> None:
        self.valid = valid

    async def is_valid(self, path: Path) -> bool:
        return self.valid


class FakeScanner:
    def __init__(self, error_for: dict[str, Exception] | None = None) -> None:
        self.error_for = error_for or {}
        self.scanned: list[Path] = []

    async def scan(self, path: Path) -> None:
        self.scanned.append(path)
        error = self.error_for.get(path.name)
        if error is not None:
            raise error
