"""Ports of the ocr domain: what the use cases need from the outside world."""

from collections import Counter
from collections.abc import AsyncIterator
from datetime import datetime
from pathlib import Path
from typing import Protocol

from src.domains.ocr.models import JobOutcome, OcrJob, PageFacts, ReceivedPdf, StoredFile


class JobRepository(Protocol):
    """The registry of jobs. Raises `RegistryUnavailableError` when it cannot be reached."""

    async def add(self, job: OcrJob) -> None: ...

    async def get(self, job_id: str) -> OcrJob | None: ...

    async def find_by_idempotency_key(self, owner: str, key: str, since: datetime) -> OcrJob | None: ...

    async def claim_next(self, now: datetime) -> OcrJob | None:
        """Moves the oldest queued job to running and returns it; None when nothing is queued."""
        ...

    async def finish(self, job_id: str, outcome: JobOutcome) -> None: ...

    async def fail_unfinished(self, now: datetime, created_before: datetime) -> list[OcrJob]:
        """Ends queued or running jobs created before `created_before` as failed; returns them as they were."""
        ...

    async def ended_with_result_before(self, moment: datetime) -> list[str]: ...

    async def mark_result_deleted(self, job_id: str, now: datetime) -> None: ...

    async def forget_idempotency_keys_before(self, moment: datetime) -> int: ...


class WorkFiles(Protocol):
    """The temporary files of the jobs: one folder per job with its input and output."""

    async def store_input(self, job_id: str, content: AsyncIterator[bytes], max_bytes: int) -> StoredFile:
        """Writes the input while hashing it. Raises `FileTooLargeError` past `max_bytes` (nothing is kept)."""
        ...

    def input_path(self, job_id: str) -> Path: ...

    def output_path(self, job_id: str) -> Path: ...

    async def hash_of(self, path: Path) -> str: ...

    async def delete_input(self, job_id: str) -> None: ...

    async def delete_job(self, job_id: str) -> None: ...

    async def clear_all(self) -> None: ...


class PdfInspector(Protocol):
    """Reads facts from a PDF without changing it."""

    async def inspect_received(self, path: Path) -> ReceivedPdf:
        """Raises `UnreadablePdfError` when the file is not a PDF that can be parsed."""
        ...

    async def inspect_pages(self, path: Path) -> tuple[PageFacts, ...]: ...

    async def image_fingerprints(self, path: Path) -> tuple[Counter[str], ...]:
        """Per page, the hashes of the raw bytes of every image it draws."""
        ...


class OcrEngine(Protocol):
    """Adds the text layer and writes the output as PDF/A."""

    async def run(self, source: Path, target: Path) -> str:
        """Returns the engine label. Raises `PdfaConversionError` or `OcrEngineError`."""
        ...


class PdfaValidator(Protocol):
    """Checks a file against the PDF/A level of the service."""

    async def is_valid(self, path: Path) -> bool: ...


class VirusScanner(Protocol):
    """Scans a file. Raises `MalwareFoundError` or `ScannerUnavailableError`."""

    async def scan(self, path: Path) -> None: ...
