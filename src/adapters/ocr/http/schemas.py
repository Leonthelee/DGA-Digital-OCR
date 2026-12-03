"""HTTP representations of the ocr contract (specs/design/ocr/openapi.yaml): camelCase, as the DGA contracts."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from src.domains.ocr.models import OcrJob

JobStateOut = Literal["queued", "running", "rejected", "failed", "completed"]
ReasonCodeOut = Literal[
    "resolutionBelowMinimum",
    "unsupportedColorMode",
    "landscapePage",
    "pdfaValidationFailed",
    "outputMalwareDetected",
    "antivirusUnavailable",
    "timeout",
    "processingError",
]


class _Out(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class ReasonOut(_Out):
    code: ReasonCodeOut
    pages: list[int]


class JobOut(_Out):
    job_id: str
    state: JobStateOut
    fine_detail: bool
    input_hash_sha256: str
    output_hash_sha256: str | None = None
    page_count: int | None = None
    pages_without_image: list[int] = []
    reasons: list[ReasonOut] = []
    language: str = "spa"
    engine: str | None = None
    created_at: datetime
    completed_at: datetime | None = None

    @classmethod
    def of(cls, job: OcrJob) -> "JobOut":
        return cls(
            job_id=job.job_id,
            state=job.state.value,
            fine_detail=job.fine_detail,
            input_hash_sha256=job.input_hash_sha256,
            output_hash_sha256=job.output_hash_sha256,
            page_count=job.page_count,
            pages_without_image=list(job.pages_without_image),
            reasons=[ReasonOut(code=r.code.value, pages=list(r.pages)) for r in job.reasons],
            language=job.language,
            engine=job.engine,
            created_at=job.created_at,
            completed_at=job.completed_at,
        )

    def body(self) -> dict[str, object]:
        return self.model_dump(mode="json", by_alias=True)
