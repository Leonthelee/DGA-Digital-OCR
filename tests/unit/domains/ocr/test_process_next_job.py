from collections import Counter

import pytest
from structlog.testing import capture_logs

from src.domains.ocr.errors import (
    MalwareFoundError,
    OcrEngineError,
    PdfaConversionError,
    ScannerUnavailableError,
)
from src.domains.ocr.models import ImageFacts, JobState, PageFacts, Reason, ReasonCode
from src.domains.ocr.services.process_next_job import ProcessNextJob
from tests.unit.domains.ocr.fakes import (
    JOB_ID,
    Clock,
    FakeEngine,
    FakeInspector,
    FakeScanner,
    FakeValidator,
    InMemoryJobs,
    MemoryFiles,
    job,
    limits,
    sha256,
)

PDF = b"%PDF scanned"
GOOD_SCAN = ImageFacts(dpi_x=300, dpi_y=300, components=1, bits_per_component=8, drawn_area=93.5)


def page(number: int, *images: ImageFacts, width: float = 8.5) -> PageFacts:
    return PageFacts(number=number, width=width, height=11.0, images=images)


class Setup:
    def __init__(
        self,
        *,
        pages: tuple[PageFacts, ...] = (page(1, GOOD_SCAN),),
        engine_error: Exception | None = None,
        engine_delay: float = 0,
        valid: bool = True,
        scanner: FakeScanner | None = None,
        output_fingerprints: tuple[Counter[str], ...] | None = None,
        timeout: float = 5,
    ) -> None:
        self.jobs = InMemoryJobs(job(fine_detail=False))
        self.files = MemoryFiles()
        self.files.files[self.files.input_path(JOB_ID)] = PDF
        self.scanner = scanner or FakeScanner()
        self.service = ProcessNextJob(
            jobs=self.jobs,
            files=self.files,
            inspector=FakeInspector(pages=pages, output_fingerprints=output_fingerprints),
            engine=FakeEngine(self.files, engine_error, engine_delay),
            validator=FakeValidator(valid),
            scanner=self.scanner,
            limits=limits(job_timeout_seconds=timeout),
            clock=Clock(),
        )

    @property
    def stored(self):  # noqa: ANN201  # the job as the registry holds it
        return self.jobs.jobs[JOB_ID]


async def test_nothing_queued_returns_false() -> None:
    setup = Setup()
    setup.jobs.jobs.clear()
    assert await setup.service.execute() is False


@pytest.mark.req("REQ-OCR-015")
@pytest.mark.req("REQ-OCR-020")
@pytest.mark.req("REQ-OCR-021")
@pytest.mark.req("REQ-OCR-027")
async def test_a_good_scan_completes_with_its_hashes_and_engine_and_keeps_only_the_output() -> None:
    setup = Setup(pages=(page(1, GOOD_SCAN), page(2)))
    assert await setup.service.execute() is True
    done = setup.stored
    assert done.state is JobState.COMPLETED
    assert done.output_hash_sha256 == sha256(PDF + b"%text-layer")
    assert (done.engine, done.has_result, done.reasons, done.pages_without_image) == (
        "ocrmypdf 17 / tesseract 5",
        True,
        (),
        (2,),
    )
    assert done.completed_at is not None
    assert list(setup.files.files) == [setup.files.output_path(JOB_ID)]


@pytest.mark.req("REQ-OCR-011")
@pytest.mark.req("REQ-OCR-013")
@pytest.mark.req("REQ-OCR-021")
async def test_a_failed_capture_check_rejects_the_job_with_every_reason_and_runs_no_ocr() -> None:
    low = ImageFacts(dpi_x=200, dpi_y=200, components=1, bits_per_component=8, drawn_area=93.5)
    setup = Setup(pages=(page(1, low), page(2, GOOD_SCAN, width=14)), engine_error=AssertionError("no OCR"))
    await setup.service.execute()
    assert setup.stored.state is JobState.REJECTED
    assert setup.stored.reasons == (
        Reason(ReasonCode.RESOLUTION_BELOW_MINIMUM, (1,)),
        Reason(ReasonCode.LANDSCAPE_PAGE, (2,)),
    )
    assert setup.files.files == {}


@pytest.mark.req("REQ-OCR-012")
async def test_a_one_bit_scan_is_rejected() -> None:
    one_bit = ImageFacts(dpi_x=300, dpi_y=300, components=1, bits_per_component=1, drawn_area=93.5)
    setup = Setup(pages=(page(1, one_bit),))
    await setup.service.execute()
    assert setup.stored.reasons == (Reason(ReasonCode.UNSUPPORTED_COLOR_MODE, (1,)),)


@pytest.mark.req("REQ-OCR-016")
async def test_an_output_whose_images_changed_fails() -> None:
    setup = Setup(output_fingerprints=(Counter({"recompressed": 1}),))
    await setup.service.execute()
    assert (setup.stored.state, setup.stored.reasons) == (
        JobState.FAILED,
        (Reason(ReasonCode.PROCESSING_ERROR),),
    )
    assert setup.files.files == {}


@pytest.mark.req("REQ-OCR-018")
@pytest.mark.parametrize(
    ("engine_error", "valid"), [(PdfaConversionError(), True), (None, False)], ids=["engine", "verapdf"]
)
async def test_an_output_that_is_not_valid_pdfa_fails(engine_error: Exception | None, valid: bool) -> None:
    setup = Setup(engine_error=engine_error, valid=valid)
    await setup.service.execute()
    assert setup.stored.reasons == (Reason(ReasonCode.PDFA_VALIDATION_FAILED),)
    assert setup.stored.has_result is False


@pytest.mark.req("REQ-OCR-019")
@pytest.mark.parametrize(
    ("error", "code"),
    [
        (MalwareFoundError(), ReasonCode.OUTPUT_MALWARE_DETECTED),
        (ScannerUnavailableError(), ReasonCode.ANTIVIRUS_UNAVAILABLE),
    ],
)
async def test_the_output_is_scanned_before_it_is_offered(error: Exception, code: ReasonCode) -> None:
    setup = Setup(scanner=FakeScanner({"output.pdf": error}))
    await setup.service.execute()
    assert (setup.stored.state, setup.stored.reasons) == (JobState.FAILED, (Reason(code),))
    assert setup.files.files == {}


async def test_an_engine_error_fails_the_job() -> None:
    setup = Setup(engine_error=OcrEngineError())
    await setup.service.execute()
    assert setup.stored.reasons == (Reason(ReasonCode.PROCESSING_ERROR),)


@pytest.mark.req("REQ-OCR-026")
async def test_a_job_over_its_time_limit_stops_and_fails_with_timeout() -> None:
    setup = Setup(engine_delay=0.5, timeout=0.05)
    await setup.service.execute()
    assert (setup.stored.state, setup.stored.reasons) == (JobState.FAILED, (Reason(ReasonCode.TIMEOUT),))
    assert setup.files.files == {}


@pytest.mark.req("REQ-OCR-028")
async def test_every_state_change_is_logged_without_file_names() -> None:
    setup = Setup()
    with capture_logs() as logs:
        await setup.service.execute()
    changes = [entry for entry in logs if entry["event"] == "ocr_job_state_changed"]
    assert [entry["state"] for entry in changes] == ["running", "completed"]
    assert all(entry["job_id"] == JOB_ID and entry["owner"] == "user-1" for entry in changes)
    assert changes[1]["input_hash_sha256"] == job().input_hash_sha256
    assert changes[1]["output_hash_sha256"] == sha256(PDF + b"%text-layer")
    assert "input.pdf" not in str(logs) and "filename" not in str(logs)
