"""Job registry on Postgres. Every driver failure becomes `RegistryUnavailableError` (OCR-503-002)."""

import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.exc import DBAPIError, IntegrityError, InterfaceError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import selectinload

from src.domains.ocr.errors import IdempotencyConflictError, RegistryUnavailableError
from src.domains.ocr.models import JobOutcome, JobState, OcrJob, Reason, ReasonCode
from src.repositories.ocr.orm_models import OcrJobReasonRow, OcrJobRow

_UNAVAILABLE = (OperationalError, InterfaceError, DBAPIError, OSError, TimeoutError)
_UNFINISHED = (JobState.QUEUED.value, JobState.RUNNING.value)


def _to_snake(code: ReasonCode) -> str:
    """Enumerations are stored in lowercase snake_case (conventions.md, rule 7)."""
    return re.sub(r"(?<!^)(?=[A-Z])", "_", code.value).lower()


_CODE_BY_STORED = {_to_snake(code): code for code in ReasonCode}


def _to_domain(row: OcrJobRow) -> OcrJob:
    return OcrJob(
        job_id=str(row.id),
        owner=row.owner,
        state=JobState(row.state),
        fine_detail=row.is_fine_detail,
        input_hash_sha256=row.input_hash_sha256,
        created_at=row.created_at,
        updated_at=row.updated_at,
        language=row.language,
        page_count=row.page_count,
        output_hash_sha256=row.output_hash_sha256,
        pages_without_image=tuple(row.pages_without_image or ()),
        reasons=tuple(Reason(_CODE_BY_STORED[r.code], tuple(r.pages or ())) for r in row.reasons),
        engine=row.engine,
        idempotency_key=row.idempotency_key,
        completed_at=row.completed_at,
        has_result=row.has_result,
    )


def _reason_rows(reasons: tuple[Reason, ...]) -> list[OcrJobReasonRow]:
    return [
        OcrJobReasonRow(position=index, code=_to_snake(reason.code), pages=list(reason.pages))
        for index, reason in enumerate(reasons)
    ]


class PostgresJobRepository:
    """Implements `JobRepository`. One session per operation, never shared between tasks."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession], retry_after_seconds: int) -> None:
        self._sessions = sessions
        self._retry_after = retry_after_seconds

    @asynccontextmanager
    async def _transaction(self) -> AsyncIterator[AsyncSession]:
        try:
            async with self._sessions() as session, session.begin():
                yield session
        except IntegrityError:
            raise  # a constraint, not an outage: the caller decides what it means
        except _UNAVAILABLE as exc:
            raise RegistryUnavailableError(self._retry_after) from exc

    async def add(self, job: OcrJob) -> None:
        row = OcrJobRow(
            id=UUID(job.job_id),
            owner=job.owner,
            state=job.state.value,
            is_fine_detail=job.fine_detail,
            input_hash_sha256=job.input_hash_sha256,
            page_count=job.page_count,
            pages_without_image=list(job.pages_without_image),
            language=job.language,
            idempotency_key=job.idempotency_key,
            has_result=job.has_result,
            created_at=job.created_at,
            updated_at=job.updated_at,
            reasons=_reason_rows(job.reasons),
        )
        try:
            async with self._transaction() as session:
                session.add(row)
        except IntegrityError as exc:
            # Two requests with the same key at the same moment: the unique constraint keeps one (REQ-OCR-009).
            raise IdempotencyConflictError() from exc

    async def get(self, job_id: str) -> OcrJob | None:
        async with self._transaction() as session:
            row = await session.scalar(
                select(OcrJobRow).options(selectinload(OcrJobRow.reasons)).where(OcrJobRow.id == UUID(job_id))
            )
            return _to_domain(row) if row else None

    async def find_by_idempotency_key(self, owner: str, key: str, since: datetime) -> OcrJob | None:
        async with self._transaction() as session:
            row = await session.scalar(
                select(OcrJobRow)
                .options(selectinload(OcrJobRow.reasons))
                .where(OcrJobRow.owner == owner, OcrJobRow.idempotency_key == key, OcrJobRow.created_at >= since)
            )
            return _to_domain(row) if row else None

    async def claim_next(self, now: datetime) -> OcrJob | None:
        oldest = (
            select(OcrJobRow.id)
            .where(OcrJobRow.state == JobState.QUEUED.value)
            .order_by(OcrJobRow.created_at, OcrJobRow.id)
            .limit(1)
            .with_for_update(skip_locked=True)
            .scalar_subquery()
        )
        async with self._transaction() as session:
            claimed = await session.scalar(
                update(OcrJobRow)
                .where(OcrJobRow.id == oldest)
                .values(state=JobState.RUNNING.value, updated_at=now)
                .returning(OcrJobRow.id)
            )
            if claimed is None:
                return None
            row = await session.scalar(
                select(OcrJobRow)
                .options(selectinload(OcrJobRow.reasons))
                .where(OcrJobRow.id == claimed)
                .execution_options(populate_existing=True)
            )
            return _to_domain(row) if row else None

    async def finish(self, job_id: str, outcome: JobOutcome) -> None:
        async with self._transaction() as session:
            row = await session.scalar(
                select(OcrJobRow).options(selectinload(OcrJobRow.reasons)).where(OcrJobRow.id == UUID(job_id))
            )
            if row is None:
                return
            row.state = outcome.state.value
            row.updated_at = outcome.ended_at
            row.completed_at = outcome.ended_at
            row.pages_without_image = list(outcome.pages_without_image)
            row.output_hash_sha256 = outcome.output_hash_sha256
            row.engine = outcome.engine
            row.has_result = outcome.has_result
            row.reasons = _reason_rows(outcome.reasons)

    async def fail_unfinished(self, now: datetime, created_before: datetime) -> list[OcrJob]:
        async with self._transaction() as session:
            rows = (
                await session.scalars(
                    select(OcrJobRow)
                    .options(selectinload(OcrJobRow.reasons))
                    .where(OcrJobRow.state.in_(_UNFINISHED), OcrJobRow.created_at < created_before)
                    .order_by(OcrJobRow.created_at, OcrJobRow.id)
                    .with_for_update()
                )
            ).all()
            before = [_to_domain(row) for row in rows]
            for row in rows:
                row.state = JobState.FAILED.value
                row.updated_at = now
                row.completed_at = now
                row.reasons = _reason_rows((Reason(ReasonCode.PROCESSING_ERROR),))
            return before

    async def ended_with_result_before(self, moment: datetime) -> list[str]:
        async with self._transaction() as session:
            ids = await session.scalars(
                select(OcrJobRow.id)
                .where(OcrJobRow.has_result.is_(True), OcrJobRow.completed_at < moment)
                .order_by(OcrJobRow.completed_at, OcrJobRow.id)
            )
            return [str(job_id) for job_id in ids]

    async def mark_result_deleted(self, job_id: str, now: datetime) -> None:
        async with self._transaction() as session:
            await session.execute(
                update(OcrJobRow).where(OcrJobRow.id == UUID(job_id)).values(has_result=False, updated_at=now)
            )

    async def forget_idempotency_keys_before(self, moment: datetime) -> int:
        async with self._transaction() as session:
            forgotten = await session.scalars(
                update(OcrJobRow)
                .where(OcrJobRow.idempotency_key.is_not(None), OcrJobRow.created_at < moment)
                .values(idempotency_key=None)
                .returning(OcrJobRow.id)
            )
            return len(forgotten.all())
