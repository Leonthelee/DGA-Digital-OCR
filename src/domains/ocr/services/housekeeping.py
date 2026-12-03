from collections.abc import Callable
from datetime import datetime, timedelta

from src.core.logging import get_logger
from src.domains.ocr.models import JobOutcome, JobState, OcrLimits, Reason, ReasonCode
from src.domains.ocr.ports import JobRepository, WorkFiles
from src.domains.ocr.services.journal import record_state

_log = get_logger("ocr_housekeeping")


class ClearWorkFolder:
    """At startup, before any request is accepted: deletes the files a stop left behind (REQ-OCR-027)."""

    def __init__(self, *, files: WorkFiles) -> None:
        self._files = files

    async def execute(self) -> None:
        await self._files.clear_all()


class RecoverUnfinishedJobs:
    """Ends the jobs a previous process left unfinished: their files were deleted at startup (REQ-OCR-027).

    Only jobs created before `started_at`: this process may already be receiving new jobs while the registry
    becomes reachable, and those must not be touched.
    """

    def __init__(self, *, jobs: JobRepository, clock: Callable[[], datetime]) -> None:
        self._jobs = jobs
        self._clock = clock

    async def execute(self, started_at: datetime) -> int:
        now = self._clock()
        unfinished = await self._jobs.fail_unfinished(now, created_before=started_at)
        outcome = JobOutcome(state=JobState.FAILED, ended_at=now, reasons=(Reason(ReasonCode.PROCESSING_ERROR),))
        for job in unfinished:
            record_state(job, JobState.FAILED, outcome)
        return len(unfinished)


class PurgeExpiredResults:
    """Deletes results past their time to live and forgets old idempotency keys (REQ-OCR-027, REQ-OCR-009)."""

    def __init__(
        self, *, jobs: JobRepository, files: WorkFiles, limits: OcrLimits, clock: Callable[[], datetime]
    ) -> None:
        self._jobs = jobs
        self._files = files
        self._limits = limits
        self._clock = clock

    async def execute(self) -> int:
        now = self._clock()
        expired = await self._jobs.ended_with_result_before(now - timedelta(seconds=self._limits.result_ttl_seconds))
        for job_id in expired:
            await self._files.delete_job(job_id)
            await self._jobs.mark_result_deleted(job_id, now)
        keys = await self._jobs.forget_idempotency_keys_before(
            now - timedelta(seconds=self._limits.idempotency_ttl_seconds)
        )
        if expired or keys:
            _log.info("ocr_results_purged", results=len(expired), idempotency_keys=keys)
        return len(expired)
