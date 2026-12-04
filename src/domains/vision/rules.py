"""Pure rules of the annotations: region normalization (REQ-VIS-003), review flags (REQ-VIS-004) and the payload."""

from collections.abc import Sequence

from src.domains.flows.models import JsonValue
from src.domains.vision.models import (
    DetectorSettings,
    PageAnnotation,
    RawDetection,
    Region,
    ReviewFlag,
    VisionClass,
)

BOX_DECIMALS = 4
CONFIDENCE_DECIMALS = 3
_CLASSES = {klass.value: klass for klass in VisionClass}
_CLASS_ORDER = {klass: position for position, klass in enumerate(VisionClass)}
_HANDWRITING = {VisionClass.HANDWRITING, VisionClass.OLD_HANDWRITING}
_FINE_DETAIL = {VisionClass.TABLE, VisionClass.DRAWING}
_AUTHENTICITY = {VisionClass.STAMP, VisionClass.SEAL, VisionClass.SIGNATURE}


def _fraction(pixels: float, size: int) -> float:
    return round(min(1.0, max(0.0, pixels / size)), BOX_DECIMALS)


def _region(detection: RawDetection, width: int, height: int, settings: DetectorSettings) -> Region | None:
    klass = _CLASSES.get(detection.class_name)
    if klass is None or klass not in settings.classes or detection.confidence < settings.confidence_threshold:
        return None
    x1, y1, x2, y2 = detection.box_px
    left, top, right, bottom = _fraction(x1, width), _fraction(y1, height), _fraction(x2, width), _fraction(y2, height)
    if not (left < right and top < bottom):
        return None
    return Region(klass, (left, top, right, bottom), round(detection.confidence, CONFIDENCE_DECIMALS))


def normalize_regions(
    detections: Sequence[RawDetection], width: int, height: int, settings: DetectorSettings
) -> tuple[Region, ...]:
    """Pixel boxes to page fractions, clamped and rounded; unwanted or degenerate detections dropped; sorted."""
    regions = [_region(detection, width, height, settings) for detection in detections]
    kept = [region for region in regions if region is not None]
    kept.sort(key=lambda region: (_CLASS_ORDER[region.klass], region.box[1], region.box[0]))
    return tuple(kept)


def review_flags(regions: Sequence[Region], fine_detail: bool) -> tuple[ReviewFlag, ...]:
    """The flags whose rule holds, sorted by value."""
    classes = {region.klass for region in regions}
    flags: set[ReviewFlag] = set()
    if classes & _HANDWRITING:
        flags.add(ReviewFlag.HANDWRITING_PRESENT)
    if classes & _FINE_DETAIL and not fine_detail:
        flags.add(ReviewFlag.FINE_DETAIL_SUGGESTED)
    if VisionClass.DAMAGE in classes:
        flags.add(ReviewFlag.DAMAGE_PRESENT)
    if classes & _AUTHENTICITY:
        flags.add(ReviewFlag.AUTHENTICITY_MARKS_PRESENT)
    return tuple(sorted(flags, key=lambda flag: flag.value))


def _region_payload(region: Region) -> JsonValue:
    return {"class": region.klass.value, "box": list(region.box), "confidence": region.confidence}


def annotations_payload(pages: Sequence[PageAnnotation]) -> list[JsonValue]:
    """The canonical shape: the node's payload and the content hashed into `result_sha256`."""
    return [
        {
            "page": page.page,
            "regions": [_region_payload(region) for region in page.regions],
            "flags": [flag.value for flag in page.flags],
        }
        for page in pages
    ]
