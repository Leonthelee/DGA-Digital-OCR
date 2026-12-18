"""Models of the vision domain: the regions a detector finds on each page and the annotations of a job."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from src.domains.flows.models import JsonValue, NodeContractVersion


class VisionClass(StrEnum):
    """Declaration order is the sort order of the regions of a page."""

    HANDWRITING = "handwriting"
    OLD_HANDWRITING = "oldHandwriting"
    TYPEWRITTEN = "typewritten"
    STAMP = "stamp"
    SEAL = "seal"
    SIGNATURE = "signature"
    TABLE = "table"
    DRAWING = "drawing"
    DAMAGE = "damage"


class AnnotationState(StrEnum):
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"
    NOT_RUN = "notRun"


class AnnotationReason(StrEnum):
    MODEL_INTEGRITY_FAILED = "modelIntegrityFailed"
    DEVICE_UNAVAILABLE = "deviceUnavailable"
    TIMEOUT = "timeout"
    PROCESSING_ERROR = "processingError"


class ReviewFlag(StrEnum):
    HANDWRITING_PRESENT = "handwritingPresent"
    FINE_DETAIL_SUGGESTED = "fineDetailSuggested"
    DAMAGE_PRESENT = "damagePresent"
    AUTHENTICITY_MARKS_PRESENT = "authenticityMarksPresent"


@dataclass(frozen=True, slots=True)
class Region:
    klass: VisionClass
    box: tuple[float, float, float, float]  # left, top, right, bottom, as fractions of the page
    confidence: float


@dataclass(frozen=True, slots=True)
class PageAnnotation:
    page: int
    regions: tuple[Region, ...]
    flags: tuple[ReviewFlag, ...]


@dataclass(frozen=True, slots=True)
class Annotations:
    """The node fields are None for the states the service derives (`pending`, `notRun`)."""

    job_id: str
    owner: str
    state: AnnotationState
    reason: AnnotationReason | None
    node_version: str | None
    node_content_sha256: str | None
    model_name: str | None
    weights_sha256: str | None
    device: str | None  # "cpu" or "cuda"
    pages: tuple[PageAnnotation, ...]
    result_sha256: str | None
    created_at: datetime | None
    completed_at: datetime | None


@dataclass(frozen=True, slots=True)
class RenderedPage:
    """A page as displayed, as RGB bytes (three bytes per pixel, row by row); lives only in memory."""

    page: int
    width: int
    height: int
    rgb: bytes


@dataclass(frozen=True, slots=True)
class RawDetection:
    class_name: str  # as the weights name it; not yet checked against `VisionClass`
    box_px: tuple[float, float, float, float]
    confidence: float


def _param(node: NodeContractVersion, name: str) -> JsonValue:
    if name not in node.params:
        raise ValueError(f"visionLayout contract without parameter {name}")
    return node.params[name]


def _int(value: JsonValue) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("visionLayout contract with a non-integer parameter")
    return value


def _number(value: JsonValue) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError("visionLayout contract with a non-numeric parameter")
    return float(value)


def _classes(value: JsonValue) -> frozenset[VisionClass]:
    if not isinstance(value, list):
        raise ValueError("visionLayout contract with a non-list classes parameter")
    return frozenset(VisionClass(str(name)) for name in value)


@dataclass(frozen=True, slots=True)
class DetectorSettings:
    weights_sha256: str
    model_name: str
    device: str
    seed: int
    raster_dpi: int
    image_size: int
    confidence_threshold: float
    iou_threshold: float
    classes: frozenset[VisionClass]

    @classmethod
    def from_contract(cls, node: NodeContractVersion) -> "DetectorSettings":
        """Reads a validated `visionLayout` contract (flows validated it on creation); anything else is a bug."""
        if node.model is None or node.determinism is None:
            raise ValueError("visionLayout contract without model or determinism")
        return cls(
            weights_sha256=node.model.weights_sha256,
            model_name=node.model.name,
            device=node.determinism.device,
            seed=node.determinism.seed,
            raster_dpi=_int(_param(node, "rasterDpi")),
            image_size=_int(_param(node, "imageSize")),
            confidence_threshold=_number(_param(node, "confidenceThreshold")),
            iou_threshold=_number(_param(node, "iouThreshold")),
            classes=_classes(_param(node, "classes")),
        )
