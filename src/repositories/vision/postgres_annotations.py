"""Annotations on Postgres: one row per job with its pages and regions. Driver failures become `VIS-503-001`."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import selectinload

from src.domains.vision.errors import AnnotationRegistryUnavailableError
from src.domains.vision.models import Annotations
from src.repositories.vision.mapping import annotation_values, page_rows, region_rows, rows_to_annotations
from src.repositories.vision.orm_models import VisionAnnotationRow

_UNAVAILABLE = (OperationalError, InterfaceError, DBAPIError, OSError, TimeoutError)


class PostgresAnnotationRepository:
    """Implements `AnnotationRepository`."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession], retry_after_seconds: int) -> None:
        self._sessions = sessions
        self._retry_after = retry_after_seconds

    @asynccontextmanager
    async def _transaction(self) -> AsyncIterator[AsyncSession]:
        try:
            async with self._sessions() as session, session.begin():
                yield session
        except _UNAVAILABLE as exc:
            raise AnnotationRegistryUnavailableError(self._retry_after) from exc

    async def save(self, annotations: Annotations) -> None:
        values = annotation_values(annotations)
        async with self._transaction() as session:
            annotation_id = await session.scalar(
                insert(VisionAnnotationRow)
                .values(**values)
                .on_conflict_do_nothing(constraint="uq_vision_annotations_job_id")
                .returning(VisionAnnotationRow.id)
            )
            if annotation_id is None:  # one per job: a second save is ignored
                return
            session.add_all(page_rows(annotation_id, annotations.pages))
            session.add_all(region_rows(annotation_id, annotations.pages))

    async def get(self, job_id: str) -> Annotations | None:
        async with self._transaction() as session:
            row = await session.scalar(
                select(VisionAnnotationRow)
                .options(selectinload(VisionAnnotationRow.pages), selectinload(VisionAnnotationRow.regions))
                .where(VisionAnnotationRow.job_id == UUID(job_id))
            )
            return None if row is None else rows_to_annotations(row)
