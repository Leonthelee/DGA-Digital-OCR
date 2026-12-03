import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from src.domains.ocr.errors import IdempotencyConflictError, RegistryUnavailableError
from src.domains.ocr.models import JobOutcome, JobState, OcrJob, Reason, ReasonCode
from src.infrastructure.datasources.postgres import create_engine, session_factory
from src.repositories.ocr.postgres_jobs import PostgresJobRepository

pytestmark = pytest.mark.integration

T0 = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)


def new_job(*, at: datetime = T0, **changes: object) -> OcrJob:
    job = OcrJob(
        job_id=str(uuid4()),
        owner="user-1",
        state=JobState.QUEUED,
        fine_detail=True,
        input_hash_sha256="a" * 64,
        created_at=at,
        updated_at=at,
        language="spa",
        page_count=3,
    )
    return replace(job, **changes)  # type: ignore[arg-type]  # test helper: keyword overrides


async def test_a_job_round_trips_with_every_field(repository: PostgresJobRepository) -> None:
    job = new_job(idempotency_key="k-1")
    await repository.add(job)
    assert await repository.get(job.job_id) == job
    assert await repository.get(str(uuid4())) is None


@pytest.mark.req("REQ-OCR-009")
async def test_the_idempotency_key_is_found_for_its_owner_inside_its_window(repository: PostgresJobRepository) -> None:
    job = new_job(idempotency_key="k-1")
    await repository.add(job)
    assert await repository.find_by_idempotency_key("user-1", "k-1", T0 - timedelta(hours=1)) == job
    assert await repository.find_by_idempotency_key("user-2", "k-1", T0 - timedelta(hours=1)) is None
    assert await repository.find_by_idempotency_key("user-1", "k-1", T0 + timedelta(seconds=1)) is None


@pytest.mark.req("REQ-OCR-009")
async def test_the_same_key_twice_for_one_owner_is_a_conflict(repository: PostgresJobRepository) -> None:
    await repository.add(new_job(idempotency_key="k-1"))
    with pytest.raises(IdempotencyConflictError):
        await repository.add(new_job(idempotency_key="k-1"))
    await repository.add(new_job(idempotency_key="k-1", owner="user-2"))


@pytest.mark.req("REQ-OCR-025")
async def test_jobs_are_claimed_oldest_first_and_never_twice(repository: PostgresJobRepository) -> None:
    jobs = [new_job(at=T0 + timedelta(seconds=n)) for n in (2, 0, 1)]
    for job in jobs:
        await repository.add(job)
    claimed = await asyncio.gather(*(repository.claim_next(T0 + timedelta(minutes=1)) for _ in range(5)))
    got = [job for job in claimed if job is not None]
    assert sorted(j.job_id for j in got) == sorted(j.job_id for j in jobs)
    assert all(j.state is JobState.RUNNING for j in got)
    assert await repository.claim_next(T0) is None
    first = await repository.claim_next(T0)
    assert first is None


async def test_the_first_claim_is_the_oldest(repository: PostgresJobRepository) -> None:
    newer, older = new_job(at=T0 + timedelta(seconds=5)), new_job(at=T0)
    await repository.add(newer)
    await repository.add(older)
    claimed = await repository.claim_next(T0 + timedelta(minutes=1))
    assert claimed is not None and claimed.job_id == older.job_id


@pytest.mark.req("REQ-OCR-021")
async def test_an_outcome_is_stored_with_its_reasons_in_order(repository: PostgresJobRepository) -> None:
    job = new_job()
    await repository.add(job)
    reasons = (Reason(ReasonCode.RESOLUTION_BELOW_MINIMUM, (1, 3)), Reason(ReasonCode.LANDSCAPE_PAGE, (2,)))
    ended = T0 + timedelta(minutes=2)
    await repository.finish(job.job_id, JobOutcome(JobState.REJECTED, ended, reasons, pages_without_image=(4,)))
    stored = await repository.get(job.job_id)
    assert stored is not None
    assert (stored.state, stored.reasons, stored.pages_without_image, stored.completed_at) == (
        JobState.REJECTED,
        reasons,
        (4,),
        ended,
    )


@pytest.mark.req("REQ-OCR-027")
async def test_unfinished_jobs_fail_at_startup(repository: PostgresJobRepository) -> None:
    queued, done = new_job(), new_job()
    await repository.add(queued)
    await repository.add(done)
    await repository.finish(
        done.job_id, JobOutcome(JobState.COMPLETED, T0, has_result=True, output_hash_sha256="b" * 64)
    )
    newer = new_job(at=T0 + timedelta(minutes=30))  # created by the new process: never touched
    await repository.add(newer)
    failed = await repository.fail_unfinished(T0 + timedelta(hours=1), created_before=T0 + timedelta(minutes=10))
    assert [j.job_id for j in failed] == [queued.job_id]
    still = await repository.get(newer.job_id)
    assert still is not None and still.state is JobState.QUEUED
    stored = await repository.get(queued.job_id)
    assert stored is not None
    assert (stored.state, stored.reasons) == (JobState.FAILED, (Reason(ReasonCode.PROCESSING_ERROR),))


@pytest.mark.req("REQ-OCR-027")
@pytest.mark.req("REQ-OCR-009")
async def test_expired_results_and_keys_are_found_and_cleared(repository: PostgresJobRepository) -> None:
    job = new_job(idempotency_key="k-1")
    await repository.add(job)
    await repository.finish(
        job.job_id, JobOutcome(JobState.COMPLETED, T0, has_result=True, output_hash_sha256="b" * 64)
    )
    assert await repository.ended_with_result_before(T0) == []
    assert await repository.ended_with_result_before(T0 + timedelta(seconds=1)) == [job.job_id]
    await repository.mark_result_deleted(job.job_id, T0 + timedelta(hours=25))
    assert await repository.ended_with_result_before(T0 + timedelta(days=9)) == []
    assert await repository.forget_idempotency_keys_before(T0 + timedelta(seconds=1)) == 1
    stored = await repository.get(job.job_id)
    assert stored is not None and (stored.has_result, stored.idempotency_key) == (False, None)


async def test_an_unreachable_database_answers_503_002() -> None:
    engine = create_engine(
        "postgresql+asyncpg://ocr:ocr@127.0.0.1:1/ocr",
        pool_size=1,
        connect_timeout_seconds=1,
        statement_timeout_seconds=1,
    )
    repository = PostgresJobRepository(session_factory(engine), retry_after_seconds=7)
    with pytest.raises(RegistryUnavailableError) as raised:
        await repository.get(str(uuid4()))
    assert raised.value.code == "OCR-503-002"
    await engine.dispose()


def test_the_migration_goes_down_and_up_again(postgres_url: str) -> None:
    from tests.integration.repositories.ocr.conftest import _alembic

    _alembic(postgres_url, "downgrade", "base")
    _alembic(postgres_url, "upgrade", "head")
