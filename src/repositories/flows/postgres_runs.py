"""Run manifests on Postgres: one row per run, one per step. Driver failures become `RegistryUnavailableError`."""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.domains.flows.errors import RegistryUnavailableError
from src.domains.flows.models import FlowRun, Mode, ModeDecidedBy, RunStep
from src.repositories.flows.mapping import run_rows_to_model, to_snake
from src.repositories.flows.orm_models import FlowRunRow, FlowRunStepRow

_UNAVAILABLE = (OperationalError, InterfaceError, DBAPIError, OSError, TimeoutError)


class PostgresRunRepository:
    """Implements `RunRepository`."""

    def __init__(
        self, sessions: async_sessionmaker[AsyncSession], retry_after_seconds: int, clock: Callable[[], datetime]
    ) -> None:
        self._sessions = sessions
        self._retry_after = retry_after_seconds
        self._clock = clock

    @asynccontextmanager
    async def _transaction(self) -> AsyncIterator[AsyncSession]:
        try:
            async with self._sessions() as session, session.begin():
                yield session
        except _UNAVAILABLE as exc:
            raise RegistryUnavailableError(self._retry_after) from exc

    async def create(self, run: FlowRun) -> None:
        values = {
            "job_id": UUID(run.job_id),
            "owner": run.owner,
            "flow_id": run.flow_id,
            "flow_version": run.flow_version,
            "flow_content_sha256": run.flow_content_sha256,
            "requested_mode": to_snake(run.requested_mode.value),
            "input_sha256": run.input_sha256,
            "created_at": self._clock(),
        }
        async with self._transaction() as session:  # a repeated job id is ignored
            await session.execute(insert(FlowRunRow).values(**values).on_conflict_do_nothing(index_elements=["job_id"]))

    async def get(self, job_id: str) -> FlowRun | None:
        async with self._transaction() as session:
            row = await session.scalar(select(FlowRunRow).where(FlowRunRow.job_id == UUID(job_id)))
            if row is None:
                return None
            steps = await session.scalars(
                select(FlowRunStepRow).where(FlowRunStepRow.flow_run_id == row.id).order_by(FlowRunStepRow.position)
            )
            return run_rows_to_model(row, list(steps))

    async def save_mode(self, job_id: str, mode: Mode, decided_by: ModeDecidedBy, share: float | None) -> None:
        async with self._transaction() as session:
            await session.execute(
                update(FlowRunRow)
                .where(FlowRunRow.job_id == UUID(job_id))
                .values(
                    mode=to_snake(mode.value),
                    mode_decided_by=decided_by.value,
                    old_handwriting_page_share=None if share is None else Decimal(str(share)),
                )
            )

    async def add_step(self, job_id: str, step: RunStep) -> None:
        async with self._transaction() as session:
            run_id = await session.scalar(select(FlowRunRow.id).where(FlowRunRow.job_id == UUID(job_id)))
            session.add(
                FlowRunStepRow(
                    flow_run_id=run_id,
                    position=step.position,
                    node_id=step.node_id,
                    kind=to_snake(step.kind.value),
                    node_version=step.node_version,
                    node_content_sha256=step.node_content_sha256,
                    section=step.section.value,
                    outcome=step.outcome.value,
                    input_sha256=step.input_sha256,
                    output_sha256=step.output_sha256,
                    result_sha256=step.result_sha256,
                    started_at=step.started_at,
                    ended_at=step.ended_at,
                )
            )

    async def finish(self, job_id: str, output_sha256: str | None) -> None:
        async with self._transaction() as session:
            await session.execute(
                update(FlowRunRow).where(FlowRunRow.job_id == UUID(job_id)).values(output_sha256=output_sha256)
            )
