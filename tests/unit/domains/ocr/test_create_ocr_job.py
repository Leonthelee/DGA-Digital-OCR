import pytest

from src.domains.ocr.errors import (
    AntivirusUnavailableError,
    EncryptedPdfError,
    FileTooLargeError,
    HashMismatchError,
    IdempotencyConflictError,
    InvalidPdfError,
    MalwareDetectedError,
    MalwareFoundError,
    RegistryUnavailableError,
    ScannerUnavailableError,
    SignedPdfError,
    TooManyPagesError,
    UnreadablePdfError,
)
from src.domains.ocr.models import JobState, NewJobRequest, ReceivedPdf
from src.domains.ocr.services.create_ocr_job import CreateOcrJob
from tests.unit.domains.ocr.fakes import (
    JOB_ID,
    Clock,
    FakeInspector,
    FakeScanner,
    InMemoryJobs,
    MemoryFiles,
    job,
    limits,
    sha256,
    stream,
)

PDF = b"%PDF-1.7 scanned page"


class Wake:
    def __init__(self) -> None:
        self.calls = 0

    def __call__(self) -> None:
        self.calls += 1


def build(
    *,
    jobs: InMemoryJobs | None = None,
    inspector: FakeInspector | None = None,
    scanner: FakeScanner | None = None,
    **limit_changes: object,
) -> tuple[CreateOcrJob, InMemoryJobs, MemoryFiles, Wake]:
    jobs = jobs or InMemoryJobs()
    files = MemoryFiles()
    wake = Wake()
    service = CreateOcrJob(
        jobs=jobs,
        files=files,
        inspector=inspector or FakeInspector(),
        scanner=scanner or FakeScanner(),
        limits=limits(**limit_changes),
        clock=Clock(),
        new_job_id=lambda: JOB_ID,
        wake_workers=wake,
    )
    return service, jobs, files, wake


def request(data: bytes = PDF, declared: str | None = None, **changes: object) -> NewJobRequest:
    return NewJobRequest(
        owner=str(changes.get("owner", "user-1")),
        file=stream(data),
        declared_hash=declared if declared is not None else sha256(data),
        fine_detail=bool(changes.get("fine_detail", False)),
        idempotency_key=changes.get("idempotency_key"),  # type: ignore[arg-type]  # test helper
    )


@pytest.mark.req("REQ-OCR-001")
@pytest.mark.req("REQ-OCR-028")
async def test_a_valid_pdf_creates_a_queued_job_and_wakes_the_workers() -> None:
    service, jobs, files, wake = build(inspector=FakeInspector(ReceivedPdf(3, False, False)))
    created = await service.execute(request(fine_detail=True))
    assert created.state is JobState.QUEUED
    assert (created.job_id, created.owner, created.fine_detail, created.page_count) == (JOB_ID, "user-1", True, 3)
    assert created.input_hash_sha256 == sha256(PDF)
    assert jobs.jobs[JOB_ID] == created
    assert files.files[files.input_path(JOB_ID)] == PDF
    assert wake.calls == 1


@pytest.mark.req("REQ-OCR-002")
async def test_the_hash_is_compared_without_case() -> None:
    service, _, _, _ = build()
    created = await service.execute(request(declared=sha256(PDF).upper()))
    assert created.input_hash_sha256 == sha256(PDF)


@pytest.mark.req("REQ-OCR-002")
async def test_a_wrong_hash_creates_nothing_and_keeps_no_file() -> None:
    service, jobs, files, wake = build()
    with pytest.raises(HashMismatchError):
        await service.execute(request(declared="0" * 64))
    assert (jobs.jobs, files.files, wake.calls) == ({}, {}, 0)


@pytest.mark.req("REQ-OCR-006")
async def test_a_file_over_the_limit_is_refused() -> None:
    service, jobs, _, _ = build(max_file_bytes=5)
    with pytest.raises(FileTooLargeError):
        await service.execute(request())
    assert jobs.jobs == {}


@pytest.mark.req("REQ-OCR-003")
@pytest.mark.parametrize("received", [UnreadablePdfError(), ReceivedPdf(0, False, False)], ids=["unreadable", "empty"])
async def test_a_file_that_is_not_a_readable_pdf_is_refused(received: object) -> None:
    service, jobs, files, _ = build(inspector=FakeInspector(received))  # type: ignore[arg-type]
    with pytest.raises(InvalidPdfError):
        await service.execute(request())
    assert (jobs.jobs, files.files) == ({}, {})


@pytest.mark.req("REQ-OCR-004")
async def test_an_encrypted_pdf_is_refused() -> None:
    service, _, _, _ = build(inspector=FakeInspector(ReceivedPdf(1, True, False)))
    with pytest.raises(EncryptedPdfError):
        await service.execute(request())


@pytest.mark.req("REQ-OCR-005")
async def test_a_signed_pdf_is_refused_because_ocr_would_break_its_signature() -> None:
    service, _, _, _ = build(inspector=FakeInspector(ReceivedPdf(1, False, True)))
    with pytest.raises(SignedPdfError):
        await service.execute(request())


@pytest.mark.req("REQ-OCR-007")
async def test_more_pages_than_allowed_is_refused() -> None:
    service, _, _, _ = build(inspector=FakeInspector(ReceivedPdf(11, False, False)))
    with pytest.raises(TooManyPagesError):
        await service.execute(request())


@pytest.mark.req("REQ-OCR-008")
async def test_malware_is_refused_before_the_pdf_is_parsed() -> None:
    inspector = FakeInspector()
    service, jobs, files, _ = build(inspector=inspector, scanner=FakeScanner({"input.pdf": MalwareFoundError()}))
    with pytest.raises(MalwareDetectedError):
        await service.execute(request())
    assert (inspector.inspected, jobs.jobs, files.files) == ([], {}, {})


@pytest.mark.req("REQ-OCR-008")
async def test_without_antivirus_nothing_is_processed() -> None:
    service, jobs, files, _ = build(scanner=FakeScanner({"input.pdf": ScannerUnavailableError()}))
    with pytest.raises(AntivirusUnavailableError) as raised:
        await service.execute(request())
    assert raised.value.retry_after_seconds == 7
    assert (jobs.jobs, files.files) == ({}, {})


@pytest.mark.req("REQ-OCR-009")
async def test_the_same_key_and_hash_returns_the_first_job_without_storing_the_file() -> None:
    first = job(idempotency_key="k-1", input_hash_sha256=sha256(PDF), job_id="11111111-1111-1111-1111-111111111111")
    service, jobs, files, wake = build(jobs=InMemoryJobs(first))
    again = await service.execute(request(idempotency_key="k-1"))
    assert again == first
    assert (len(jobs.jobs), files.files, wake.calls) == (1, {}, 0)


@pytest.mark.req("REQ-OCR-009")
async def test_the_same_key_with_another_file_is_a_conflict() -> None:
    first = job(idempotency_key="k-1", input_hash_sha256=sha256(b"other"))
    service, _, _, _ = build(jobs=InMemoryJobs(first))
    with pytest.raises(IdempotencyConflictError):
        await service.execute(request(idempotency_key="k-1"))


@pytest.mark.req("REQ-OCR-009")
async def test_a_key_of_another_owner_or_too_old_does_not_count() -> None:
    other_owner = job(idempotency_key="k-1", owner="user-2", job_id="22222222-2222-2222-2222-222222222222")
    service, jobs, _, _ = build(jobs=InMemoryJobs(other_owner))
    created = await service.execute(request(idempotency_key="k-1"))
    assert created.job_id == JOB_ID
    assert len(jobs.jobs) == 2


async def test_a_registry_failure_keeps_no_file() -> None:
    class BrokenJobs(InMemoryJobs):
        async def add(self, job: object) -> None:
            raise RegistryUnavailableError(7)

    service, _, files, _ = build(jobs=BrokenJobs())
    with pytest.raises(RegistryUnavailableError):
        await service.execute(request())
    assert files.files == {}
