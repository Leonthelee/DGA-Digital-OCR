"""Shared in-memory and simulated infrastructure doubles for OCR contract and load tests."""

import asyncio
import itertools
import shutil
import threading
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import anyio

from src.domains.ocr.errors import IdempotencyConflictError, MalwareFoundError
from src.domains.ocr.models import JobOutcome, JobState, OcrJob, Reason, ReasonCode

EICAR_PREFIX = b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR"


class ConcurrentInMemoryJobs:
    """Asyncio-safe in-memory JobRepository preserving idempotency semantics."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._jobs: dict[str, OcrJob] = {}
        self._idempotency: dict[tuple[str, str], str] = {}

    async def add(self, job: OcrJob) -> None:
        async with self._lock:
            if job.idempotency_key is not None:
                key = (job.owner, job.idempotency_key)
                existing_id = self._idempotency.get(key)
                if existing_id is not None and existing_id != job.job_id:
                    raise IdempotencyConflictError()
                self._idempotency[key] = job.job_id
            self._jobs[job.job_id] = job

    async def get(self, job_id: str) -> OcrJob | None:
        return self._jobs.get(job_id)

    async def find_by_idempotency_key(self, owner: str, key: str, since: datetime) -> OcrJob | None:
        async with self._lock:
            job_id = self._idempotency.get((owner, key))
            job = self._jobs.get(job_id) if job_id is not None else None
            if job is None or job.created_at < since:
                return None
            return job

    async def claim_next(self, now: datetime) -> OcrJob | None:
        async with self._lock:
            queued = sorted(
                (j for j in self._jobs.values() if j.state is JobState.QUEUED),
                key=lambda j: j.created_at,
            )
            if not queued:
                return None
            claimed = replace(queued[0], state=JobState.RUNNING, updated_at=now)
            self._jobs[claimed.job_id] = claimed
            return claimed

    async def finish(self, job_id: str, outcome: JobOutcome) -> None:
        async with self._lock:
            current = self._jobs[job_id]
            self._jobs[job_id] = replace(
                current,
                state=outcome.state,
                reasons=outcome.reasons,
                pages_without_image=outcome.pages_without_image,
                output_hash_sha256=outcome.output_hash_sha256,
                engine=outcome.engine,
                completed_at=outcome.ended_at,
                updated_at=outcome.ended_at,
                has_result=outcome.has_result,
            )

    async def fail_unfinished(self, now: datetime, created_before: datetime) -> list[OcrJob]:
        async with self._lock:
            unfinished = [
                j
                for j in self._jobs.values()
                if j.state in (JobState.QUEUED, JobState.RUNNING) and j.created_at < created_before
            ]
            outcome = JobOutcome(JobState.FAILED, now, reasons=(Reason(ReasonCode.PROCESSING_ERROR),))
            for j in unfinished:
                self._jobs[j.job_id] = replace(
                    j,
                    state=outcome.state,
                    reasons=outcome.reasons,
                    completed_at=outcome.ended_at,
                    updated_at=outcome.ended_at,
                    has_result=False,
                )
            return unfinished

    async def ended_with_result_before(self, moment: datetime) -> list[str]:
        async with self._lock:
            return [
                j.job_id
                for j in self._jobs.values()
                if j.has_result and j.completed_at is not None and j.completed_at < moment
            ]

    async def mark_result_deleted(self, job_id: str, now: datetime) -> None:
        async with self._lock:
            if job_id in self._jobs:
                self._jobs[job_id] = replace(self._jobs[job_id], has_result=False, updated_at=now)

    async def forget_idempotency_keys_before(self, moment: datetime) -> int:
        async with self._lock:
            old = [j for j in self._jobs.values() if j.idempotency_key and j.created_at < moment]
            for j in old:
                self._idempotency.pop((j.owner, j.idempotency_key or ""), None)
                self._jobs[j.job_id] = replace(j, idempotency_key=None)
            return len(old)


class SimulatedVirusScanner:
    """Simulates ClamAV IPC scan latency and rejects EICAR test signatures."""

    async def scan(self, path: Path) -> None:
        await asyncio.sleep(0.015)
        head = await anyio.to_thread.run_sync(lambda: path.read_bytes()[:128])
        if EICAR_PREFIX in head:
            raise MalwareFoundError()


class SimulatedOcrEngine:
    """Simulates OCRmyPDF latency while preserving image streams for REQ-OCR-016."""

    def __init__(
        self,
        delays: tuple[float, ...] = (0.35, 0.45, 0.55, 0.65),
        gate: threading.Event | None = None,
    ) -> None:
        self._delays = itertools.cycle(delays)
        self._gate = gate

    async def run(self, source: Path, target: Path) -> str:
        if self._gate is not None:
            await anyio.to_thread.run_sync(self._gate.wait, 10.0)
        delay = next(self._delays)
        if delay > 0:
            await asyncio.sleep(delay)
        await anyio.to_thread.run_sync(shutil.copy2, source, target)
        return "ocrmypdf-harness 17 / tesseract-sim 5"


class SimulatedPdfaValidator:
    """Simulates veraPDF PDF/A-2b validation latency."""

    async def is_valid(self, path: Path) -> bool:
        await asyncio.sleep(0.02)
        return True
