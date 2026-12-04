"""HTTP representations of the vision contract (specs/design/vision/openapi.yaml): camelCase, as the DGA contracts."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from pydantic.alias_generators import to_camel

from src.domains.vision.models import Annotations, PageAnnotation, Region

ClassOut = Literal[
    "handwriting", "oldHandwriting", "typewritten", "stamp", "seal", "signature", "table", "drawing", "damage"
]
FlagOut = Literal["handwritingPresent", "fineDetailSuggested", "damagePresent", "authenticityMarksPresent"]
StateOut = Literal["pending", "completed", "failed", "notRun"]
ReasonOut = Literal["modelIntegrityFailed", "deviceUnavailable", "timeout", "processingError"]
DeviceOut = Literal["cpu", "cuda"]
Sha256Out = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class _Out(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class RegionOut(_Out):
    # `class` is a Python keyword, so the attribute is `klass` and only the JSON name is `class`.
    klass: ClassOut = Field(alias="class")
    box: tuple[float, float, float, float]
    confidence: float

    @classmethod
    def of(cls, region: Region) -> "RegionOut":
        return cls.model_validate({"class": region.klass.value, "box": region.box, "confidence": region.confidence})


class PageAnnotationOut(_Out):
    page: int
    regions: list[RegionOut]
    flags: list[FlagOut]

    @classmethod
    def of(cls, page: PageAnnotation) -> "PageAnnotationOut":
        return cls(
            page=page.page,
            regions=[RegionOut.of(region) for region in page.regions],
            flags=[flag.value for flag in page.flags],
        )


class AnnotationsOut(_Out):
    job_id: str
    state: StateOut
    reason: ReasonOut | None = None
    node_version: str | None = None
    node_content_sha256: Sha256Out | None = None
    model_name: str | None = None
    weights_sha256: Sha256Out | None = None
    device: DeviceOut | None = None
    result_sha256: Sha256Out | None = None
    pages: list[PageAnnotationOut]
    completed_at: datetime | None = None

    @classmethod
    def of(cls, annotations: Annotations) -> "AnnotationsOut":
        """Explicit mapping: the owner and the creation time are not part of the contract and never leave."""
        return cls(
            job_id=annotations.job_id,
            state=annotations.state.value,
            reason=annotations.reason.value if annotations.reason else None,
            node_version=annotations.node_version,
            node_content_sha256=annotations.node_content_sha256,
            model_name=annotations.model_name,
            weights_sha256=annotations.weights_sha256,
            device=annotations.device,  # type: ignore[arg-type]  # "cpu" or "cuda" by the node contract
            result_sha256=annotations.result_sha256,
            pages=[PageAnnotationOut.of(page) for page in annotations.pages],
            completed_at=annotations.completed_at,
        )

    def body(self) -> dict[str, object]:
        return self.model_dump(mode="json", by_alias=True)
