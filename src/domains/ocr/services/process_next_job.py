import asyncio
from collections.abc import Callable
from datetime import datetime

from src.domains.ocr.errors import (
    MalwareFoundError,
    OcrEngineError,
    PdfaConversionError,
    ScannerUnavailableError,
    UnreadablePdfError,
)
from src.domains.ocr.models import JobOutcome, JobState, OcrJob, OcrLimits, Reason, ReasonCode
from src.domains.ocr.ports import JobRepository, OcrEngine, PdfaValidator, PdfInspector, VirusScanner, WorkFiles
from src.domains.ocr.rules import judge_capture
from src.domains.ocr.services.journal import record_state

# Failures of the programs and the disk that end the job instead of leaving it running.
_PROCESSING_FAILURES = (OcrEngineError, UnreadablePdfError, OSError)


class ProcessNextJob:
    """Runs the oldest queued job to its end: checks, OCR, PDF/A, antivirus (REQ-OCR-011 to REQ-OCR-026)."""

    def __init__(  # noqa: PLR0913  # one collaborator per port, injected by the container
        self,
        *,
        jobs: JobRepository,
        files: WorkFiles,
        inspector: PdfInspector,
        engine: OcrEngine,
        validator: PdfaValidator,
        scanner: VirusScanner,
        limits: OcrLimits,
        clock: Callable[[], datetime],
    ) -> None:
        self._jobs = jobs
        self._files = files
        self._inspector = inspector
        self._engine = engine
        self._validator = validator
        self._scanner = scanner
        self._limits = limits
        self._clock = clock

    async def execute(self) -> bool:
        """Processes one job; False when nothing was queued."""
        job = await self._jobs.claim_next(self._clock())
        if job is None:
            return False
        record_state(job, JobState.RUNNING)
        try:
            async with asyncio.timeout(self._limits.job_timeout_seconds):
                outcome = await self._process(job)
        except TimeoutError:
            outcome = self._ended(JobState.FAILED, Reason(ReasonCode.TIMEOUT))
        except _PROCESSING_FAILURES:
            outcome = self._ended(JobState.FAILED, Reason(ReasonCode.PROCESSING_ERROR))
        if outcome.state is JobState.COMPLETED:
            await self._files.delete_input(job.job_id)
        else:
            await self._files.delete_job(job.job_id)
        await self._jobs.finish(job.job_id, outcome)
        record_state(job, outcome.state, outcome)
        return True

    async def _process(self, job: OcrJob) -> JobOutcome:
        source = self._files.input_path(job.job_id)
        target = self._files.output_path(job.job_id)
        verdict = judge_capture(await self._inspector.inspect_pages(source), job.fine_detail)
        if verdict.reasons:
            return self._ended(JobState.REJECTED, *verdict.reasons, pages_without_image=verdict.pages_without_image)
        try:
            engine = await self._engine.run(source, target)
        except PdfaConversionError:
            return self._ended(JobState.FAILED, Reason(ReasonCode.PDFA_VALIDATION_FAILED))
        if await self._inspector.image_fingerprints(source) != await self._inspector.image_fingerprints(target):
            return self._ended(JobState.FAILED, Reason(ReasonCode.PROCESSING_ERROR))  # REQ-OCR-016 guard
        if not await self._validator.is_valid(target):
            return self._ended(JobState.FAILED, Reason(ReasonCode.PDFA_VALIDATION_FAILED))
        failed_scan = await self._scan_output(job)
        if failed_scan is not None:
            return failed_scan
        return JobOutcome(
            state=JobState.COMPLETED,
            ended_at=self._clock(),
            pages_without_image=verdict.pages_without_image,
            output_hash_sha256=await self._files.hash_of(target),
            engine=engine,
            has_result=True,
        )

    async def _scan_output(self, job: OcrJob) -> JobOutcome | None:
        try:
            await self._scanner.scan(self._files.output_path(job.job_id))
        except MalwareFoundError:
            return self._ended(JobState.FAILED, Reason(ReasonCode.OUTPUT_MALWARE_DETECTED))
        except ScannerUnavailableError:
            return self._ended(JobState.FAILED, Reason(ReasonCode.ANTIVIRUS_UNAVAILABLE))
        return None

    def _ended(self, state: JobState, *reasons: Reason, pages_without_image: tuple[int, ...] = ()) -> JobOutcome:
        return JobOutcome(state=state, ended_at=self._clock(), reasons=reasons, pages_without_image=pages_without_image)
