import pytest

from src.domains.ocr.errors import JobNotFoundError, ResultNotReadyError
from src.domains.ocr.models import JobState, Reason, ReasonCode
from src.domains.ocr.services.get_ocr_job import GetOcrJob
from src.domains.ocr.services.get_ocr_job_result import GetOcrJobResult
from src.domains.ocr.services.housekeeping import ClearWorkFolder, PurgeExpiredResults, RecoverUnfinishedJobs
from tests.unit.domains.ocr.fakes import JOB_ID, START, Clock, InMemoryJobs, MemoryFiles, job, limits


@pytest.mark.req("REQ-OCR-021")
async def test_the_owner_reads_the_state_of_the_job() -> None:
    stored = job(state=JobState.REJECTED, reasons=(Reason(ReasonCode.LANDSCAPE_PAGE, (2,)),))
    assert await GetOcrJob(jobs=InMemoryJobs(stored)).execute("user-1", JOB_ID) == stored


@pytest.mark.req("REQ-OCR-022")
@pytest.mark.parametrize(
    ("owner", "job_id"),
    [("user-2", JOB_ID), ("user-1", "not-a-uuid"), ("user-1", "0" * 8 + "-0000-0000-0000-" + "0" * 12)],
)
async def test_another_owner_an_invalid_id_or_a_missing_job_share_the_404(owner: str, job_id: str) -> None:
    with pytest.raises(JobNotFoundError):
        await GetOcrJob(jobs=InMemoryJobs(job())).execute(owner, job_id)


def result_service(stored_job: object) -> tuple[GetOcrJobResult, MemoryFiles]:
    jobs = InMemoryJobs(stored_job)  # type: ignore[arg-type]
    files = MemoryFiles()
    return GetOcrJobResult(get_job=GetOcrJob(jobs=jobs), files=files), files


@pytest.mark.req("REQ-OCR-023")
async def test_a_completed_job_gives_its_output_and_hash() -> None:
    service, files = result_service(job(state=JobState.COMPLETED, output_hash_sha256="ab" * 32, has_result=True))
    result = await service.execute("user-1", JOB_ID)
    assert (result.path, result.sha256) == (files.output_path(JOB_ID), "ab" * 32)


@pytest.mark.req("REQ-OCR-023")
@pytest.mark.parametrize("state", [JobState.QUEUED, JobState.RUNNING, JobState.REJECTED, JobState.FAILED])
async def test_a_job_that_did_not_complete_has_no_result(state: JobState) -> None:
    service, _ = result_service(job(state=state))
    with pytest.raises(ResultNotReadyError):
        await service.execute("user-1", JOB_ID)


@pytest.mark.req("REQ-OCR-022")
@pytest.mark.req("REQ-OCR-027")
async def test_a_deleted_result_or_another_owner_answers_404() -> None:
    deleted, _ = result_service(job(state=JobState.COMPLETED, output_hash_sha256="ab" * 32, has_result=False))
    with pytest.raises(JobNotFoundError):
        await deleted.execute("user-1", JOB_ID)
    foreign, _ = result_service(job(state=JobState.COMPLETED, output_hash_sha256="ab" * 32, has_result=True))
    with pytest.raises(JobNotFoundError):
        await foreign.execute("user-2", JOB_ID)


@pytest.mark.req("REQ-OCR-027")
async def test_startup_empties_the_work_folder() -> None:
    files = MemoryFiles()
    files.files[files.input_path(JOB_ID)] = b"%PDF left behind"
    await ClearWorkFolder(files=files).execute()
    assert files.cleared and files.files == {}


@pytest.mark.req("REQ-OCR-027")
async def test_startup_fails_only_the_jobs_a_previous_process_left_unfinished() -> None:
    running = job(state=JobState.RUNNING)
    done = job(job_id="33333333-3333-3333-3333-333333333333", state=JobState.COMPLETED, has_result=True)
    fresh = job(job_id="44444444-4444-4444-4444-444444444444", created_at=START.replace(hour=13))
    jobs = InMemoryJobs(running, done, fresh)
    recovered = await RecoverUnfinishedJobs(jobs=jobs, clock=Clock()).execute(
        started_at=START.replace(hour=12, minute=30)
    )
    assert recovered == 1
    assert (jobs.jobs[JOB_ID].state, jobs.jobs[JOB_ID].reasons) == (
        JobState.FAILED,
        (Reason(ReasonCode.PROCESSING_ERROR),),
    )
    assert jobs.jobs[done.job_id].state is JobState.COMPLETED
    assert jobs.jobs[fresh.job_id].state is JobState.QUEUED  # created by this process: untouched


@pytest.mark.req("REQ-OCR-027")
@pytest.mark.req("REQ-OCR-009")
async def test_results_and_idempotency_keys_are_forgotten_after_their_time_to_live() -> None:
    old = job(state=JobState.COMPLETED, has_result=True, completed_at=START, idempotency_key="k")
    jobs, files = InMemoryJobs(old), MemoryFiles()
    files.files[files.output_path(JOB_ID)] = b"%PDF"
    clock = Clock()
    purge = PurgeExpiredResults(jobs=jobs, files=files, limits=limits(), clock=clock)
    assert await purge.execute() == 0
    clock.advance(3601)
    assert await purge.execute() == 1
    assert files.files == {}
    assert (jobs.jobs[JOB_ID].has_result, jobs.jobs[JOB_ID].idempotency_key) == (False, None)
    assert jobs.jobs[JOB_ID].state is JobState.COMPLETED  # the row stays, as the audit trail (decision 15)
