from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

from src.domains.ocr.errors import (
    AntivirusUnavailableError,
    EncryptedPdfError,
    HashMismatchError,
    IdempotencyConflictError,
    InvalidPdfError,
    MalwareDetectedError,
    MalwareFoundError,
    ScannerUnavailableError,
    SignedPdfError,
    TooManyPagesError,
    UnreadablePdfError,
)
from src.domains.ocr.models import JobState, NewJobRequest, OcrJob, OcrLimits, ReceivedPdf
from src.domains.ocr.ports import JobRepository, PdfInspector, VirusScanner, WorkFiles
from src.domains.ocr.services.journal import record_state


class CreateOcrJob:
    """Receives one PDF, checks it can be processed, and queues its OCR job (createOcrJob)."""

    def __init__(  # noqa: PLR0913  # one collaborator per port, injected by the container
        self,
        *,
        jobs: JobRepository,
        files: WorkFiles,
        inspector: PdfInspector,
        scanner: VirusScanner,
        limits: OcrLimits,
        clock: Callable[[], datetime],
        new_job_id: Callable[[], str],
        wake_workers: Callable[[], None],
    ) -> None:
        self._jobs = jobs
        self._files = files
        self._inspector = inspector
        self._scanner = scanner
        self._limits = limits
        self._clock = clock
        self._new_job_id = new_job_id
        self._wake_workers = wake_workers

    async def execute(self, request: NewJobRequest) -> OcrJob:
        declared = request.declared_hash.lower()
        repeated = await self._repeated(request, declared)
        if repeated is not None:
            return repeated  # REQ-OCR-009: the same request twice creates one job
        job_id = self._new_job_id()
        try:
            received = await self._receive(job_id, request, declared)
            now = self._clock()
            job = OcrJob(
                job_id=job_id,
                owner=request.owner,
                state=JobState.QUEUED,
                fine_detail=request.fine_detail,
                input_hash_sha256=declared,
                created_at=now,
                updated_at=now,
                language=self._limits.language,
                page_count=received.page_count,
                idempotency_key=request.idempotency_key,
            )
            await self._jobs.add(job)
        except BaseException:
            await self._files.delete_job(job_id)  # a refused or failed request keeps no file (REQ-OCR-027)
            raise
        record_state(job, JobState.QUEUED)
        self._wake_workers()
        return job

    async def _repeated(self, request: NewJobRequest, declared: str) -> OcrJob | None:
        if not request.idempotency_key:
            return None
        since = self._clock() - timedelta(seconds=self._limits.idempotency_ttl_seconds)
        previous = await self._jobs.find_by_idempotency_key(request.owner, request.idempotency_key, since)
        if previous is None:
            return None
        if previous.input_hash_sha256 != declared:
            raise IdempotencyConflictError()
        return previous

    async def _receive(self, job_id: str, request: NewJobRequest, declared: str) -> ReceivedPdf:
        stored = await self._files.store_input(job_id, request.file, self._limits.max_file_bytes)
        if stored.sha256 != declared:
            raise HashMismatchError()
        path = self._files.input_path(job_id)
        await self._scan(path)  # before parsing: a hostile file is refused before any PDF code reads it
        return await self._inspect(path)

    async def _scan(self, path: Path) -> None:
        try:
            await self._scanner.scan(path)
        except MalwareFoundError as exc:
            raise MalwareDetectedError() from exc
        except ScannerUnavailableError as exc:
            raise AntivirusUnavailableError(self._limits.retry_after_seconds) from exc

    async def _inspect(self, path: Path) -> ReceivedPdf:
        try:
            received = await self._inspector.inspect_received(path)
        except UnreadablePdfError as exc:
            raise InvalidPdfError() from exc
        if received.is_encrypted:
            raise EncryptedPdfError()
        if received.page_count < 1:
            raise InvalidPdfError()
        if received.is_signed:
            raise SignedPdfError()
        if received.page_count > self._limits.max_pages:
            raise TooManyPagesError(self._limits.max_pages)
        return received
