"""Domain model of the OCR box: jobs, their states and reasons, and the facts read from a PDF."""

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from pathlib import Path


class JobState(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    REJECTED = "rejected"
    FAILED = "failed"
    COMPLETED = "completed"

    @property
    def is_final(self) -> bool:
        return self in (JobState.REJECTED, JobState.FAILED, JobState.COMPLETED)


class ReasonCode(StrEnum):
    """Why a job did not complete. The order here is the order reasons are reported in."""

    RESOLUTION_BELOW_MINIMUM = "resolutionBelowMinimum"
    UNSUPPORTED_COLOR_MODE = "unsupportedColorMode"
    LANDSCAPE_PAGE = "landscapePage"
    PDFA_VALIDATION_FAILED = "pdfaValidationFailed"
    OUTPUT_MALWARE_DETECTED = "outputMalwareDetected"
    ANTIVIRUS_UNAVAILABLE = "antivirusUnavailable"
    TIMEOUT = "timeout"
    PROCESSING_ERROR = "processingError"

    @property
    def final_state(self) -> JobState:
        capture = (ReasonCode.RESOLUTION_BELOW_MINIMUM, ReasonCode.UNSUPPORTED_COLOR_MODE, ReasonCode.LANDSCAPE_PAGE)
        return JobState.REJECTED if self in capture else JobState.FAILED


@dataclass(frozen=True, slots=True)
class Reason:
    code: ReasonCode
    pages: tuple[int, ...] = ()


@dataclass(frozen=True, slots=True)
class OcrJob:
    job_id: str
    owner: str
    state: JobState
    fine_detail: bool
    input_hash_sha256: str
    created_at: datetime
    updated_at: datetime
    language: str
    page_count: int | None = None
    output_hash_sha256: str | None = None
    pages_without_image: tuple[int, ...] = ()
    reasons: tuple[Reason, ...] = ()
    engine: str | None = None
    idempotency_key: str | None = None
    completed_at: datetime | None = None
    has_result: bool = False


@dataclass(frozen=True, slots=True)
class JobOutcome:
    """How a job ended: the final state and what the job reports with it."""

    state: JobState
    ended_at: datetime
    reasons: tuple[Reason, ...] = ()
    pages_without_image: tuple[int, ...] = ()
    output_hash_sha256: str | None = None
    engine: str | None = None
    has_result: bool = False


@dataclass(frozen=True, slots=True)
class ImageFacts:
    """One image drawn on a page. `drawn_area` is in square inches; the main image of a page is the largest."""

    dpi_x: float
    dpi_y: float
    components: int
    bits_per_component: int
    drawn_area: float


@dataclass(frozen=True, slots=True)
class PageFacts:
    """A page as displayed (rotation applied): its size in inches and the images it draws."""

    number: int
    width: float
    height: float
    images: tuple[ImageFacts, ...] = ()


@dataclass(frozen=True, slots=True)
class ReceivedPdf:
    page_count: int
    is_encrypted: bool
    is_signed: bool


@dataclass(frozen=True, slots=True)
class CaptureVerdict:
    reasons: tuple[Reason, ...] = ()
    pages_without_image: tuple[int, ...] = ()


@dataclass(frozen=True, slots=True)
class StoredFile:
    sha256: str
    size_bytes: int


@dataclass(frozen=True, slots=True)
class JobResult:
    path: Path
    sha256: str


@dataclass(frozen=True, slots=True)
class OcrLimits:
    max_file_bytes: int
    max_pages: int
    job_timeout_seconds: float
    result_ttl_seconds: int
    idempotency_ttl_seconds: int
    retry_after_seconds: int
    language: str


@dataclass(frozen=True, slots=True)
class NewJobRequest:
    owner: str
    file: AsyncIterator[bytes] = field(repr=False)
    declared_hash: str
    fine_detail: bool = False
    idempotency_key: str | None = None
