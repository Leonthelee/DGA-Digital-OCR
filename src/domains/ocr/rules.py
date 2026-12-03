"""Capture specifications of the DGA digitization procedure (§8) that a machine can measure."""

from collections.abc import Sequence

from src.domains.ocr.models import CaptureVerdict, ImageFacts, PageFacts, Reason, ReasonCode

MIN_DPI = 300
FINE_DETAIL_MIN_DPI = 600
# A dpi computed from a page size in points is rarely an exact integer: a 300 dpi scan may read as 299.98.
DPI_TOLERANCE = 0.01
ACCEPTED_BITS_PER_COMPONENT = 8
ACCEPTED_COMPONENTS = (1, 3)  # 8-bit grayscale or 24-bit RGB


def main_image(page: PageFacts) -> ImageFacts | None:
    """The image that carries the scan: the one drawn over the largest area (decision 14)."""
    return max(page.images, key=lambda image: image.drawn_area, default=None)


def _below_resolution(image: ImageFacts, fine_detail: bool) -> bool:
    minimum = FINE_DETAIL_MIN_DPI if fine_detail else MIN_DPI
    return min(image.dpi_x, image.dpi_y) < minimum * (1 - DPI_TOLERANCE)


def _unsupported_color(image: ImageFacts) -> bool:
    return not (image.bits_per_component == ACCEPTED_BITS_PER_COMPONENT and image.components in ACCEPTED_COMPONENTS)


def judge_capture(pages: Sequence[PageFacts], fine_detail: bool) -> CaptureVerdict:
    """Every reason found on every page, so the scan is captured again only once (REQ-OCR-011 to REQ-OCR-014)."""
    found: dict[ReasonCode, list[int]] = {code: [] for code in ReasonCode}
    without_image: list[int] = []
    for page in sorted(pages, key=lambda p: p.number):
        if page.width > page.height:
            found[ReasonCode.LANDSCAPE_PAGE].append(page.number)
        image = main_image(page)
        if image is None:
            without_image.append(page.number)
            continue
        if _below_resolution(image, fine_detail):
            found[ReasonCode.RESOLUTION_BELOW_MINIMUM].append(page.number)
        if _unsupported_color(image):
            found[ReasonCode.UNSUPPORTED_COLOR_MODE].append(page.number)
    reasons = tuple(Reason(code, tuple(numbers)) for code, numbers in found.items() if numbers)
    return CaptureVerdict(reasons=reasons, pages_without_image=tuple(without_image))
