from uuid import uuid4

import pytest
from testcontainers.postgres import PostgresContainer

from src.domains.flows.canonical import result_sha256
from src.domains.vision.errors import AnnotationRegistryUnavailableError
from src.domains.vision.models import (
    AnnotationReason,
    Annotations,
    AnnotationState,
    PageAnnotation,
    Region,
    ReviewFlag,
    VisionClass,
)
from src.domains.vision.rules import annotations_payload
from src.infrastructure.datasources.postgres import create_engine, session_factory
from src.repositories.vision.postgres_annotations import PostgresAnnotationRepository
from tests.integration.repositories.flows.conftest import alembic
from tests.unit.domains.flows.fakes import NOW

pytestmark = [pytest.mark.integration, pytest.mark.req("REQ-VIS-010")]

PAGES = (
    PageAnnotation(
        1,
        (
            Region(VisionClass.OLD_HANDWRITING, (0.1234, 0.2, 0.5, 0.6), 0.875),
            Region(VisionClass.OLD_HANDWRITING, (0.6, 0.2, 0.9, 0.6), 0.5),
            Region(VisionClass.STAMP, (0.0001, 0.7, 0.9999, 1.0), 0.25),
        ),
        (ReviewFlag.AUTHENTICITY_MARKS_PRESENT, ReviewFlag.HANDWRITING_PRESENT),
    ),
    PageAnnotation(2, (), (ReviewFlag.DAMAGE_PRESENT,)),  # no regions, but the page and its flag exist
    PageAnnotation(3, (Region(VisionClass.TABLE, (0.1, 0.1, 0.9, 0.9), 0.99),), (ReviewFlag.FINE_DETAIL_SUGGESTED,)),
)


def _annotations(job_id: str, **changes: object) -> Annotations:
    values: dict[str, object] = {
        "job_id": job_id,
        "owner": "alice",
        "state": AnnotationState.COMPLETED,
        "reason": None,
        "node_version": "1.0.0",
        "node_content_sha256": "c" * 64,
        "model_name": "yolov8n-dga",
        "weights_sha256": "a" * 64,
        "device": "cpu",
        "pages": PAGES,
        "result_sha256": result_sha256(annotations_payload(PAGES)),
        "created_at": NOW,
        "completed_at": NOW,
    }
    return Annotations(**{**values, **changes})  # type: ignore[arg-type]  # the test overrides typed fields


async def test_a_completed_annotation_is_read_back_equal_and_its_hash_can_be_recomputed(
    repository: PostgresAnnotationRepository,
) -> None:
    saved = _annotations(str(uuid4()))
    await repository.save(saved)

    read = await repository.get(saved.job_id)

    assert read == saved
    assert read is not None
    assert result_sha256(annotations_payload(read.pages)) == read.result_sha256


async def test_a_failed_annotation_keeps_its_reason(repository: PostgresAnnotationRepository) -> None:
    saved = _annotations(
        str(uuid4()),
        state=AnnotationState.FAILED,
        reason=AnnotationReason.MODEL_INTEGRITY_FAILED,
        pages=(),
        result_sha256=None,
    )
    await repository.save(saved)

    assert await repository.get(saved.job_id) == saved


async def test_a_second_save_for_the_same_job_is_ignored(repository: PostgresAnnotationRepository) -> None:
    first = _annotations(str(uuid4()))
    await repository.save(first)
    await repository.save(
        _annotations(
            first.job_id, state=AnnotationState.FAILED, reason=AnnotationReason.TIMEOUT, pages=(), result_sha256=None
        )
    )

    assert await repository.get(first.job_id) == first


async def test_an_unknown_job_is_none(repository: PostgresAnnotationRepository) -> None:
    assert await repository.get(str(uuid4())) is None


async def test_an_unreachable_database_is_unavailable() -> None:
    engine = create_engine(
        "postgresql+asyncpg://ocr:ocr@127.0.0.1:1/ocr",
        pool_size=1,
        connect_timeout_seconds=1,
        statement_timeout_seconds=1,
    )
    repository = PostgresAnnotationRepository(session_factory(engine), retry_after_seconds=7)
    try:
        with pytest.raises(AnnotationRegistryUnavailableError) as read:
            await repository.get(str(uuid4()))
        with pytest.raises(AnnotationRegistryUnavailableError):
            await repository.save(_annotations(str(uuid4())))
        assert read.value.retry_after_seconds == 7
    finally:
        await engine.dispose()


def test_the_annotation_migration_goes_down_and_up_again() -> None:
    test_password = "ocr"  # noqa: S105  # throwaway local test database
    with PostgresContainer("postgres:16.4", username="ocr", password=test_password, dbname="ocr") as container:
        url = container.get_connection_url(driver="asyncpg")
        alembic(url, "upgrade", "head")
        alembic(url, "downgrade", "-1")
        alembic(url, "upgrade", "head")
