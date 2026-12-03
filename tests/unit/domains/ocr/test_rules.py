import pytest

from src.domains.ocr.models import ImageFacts, PageFacts, Reason, ReasonCode
from src.domains.ocr.rules import judge_capture, main_image

LETTER = (8.5, 11.0)


def scan(dpi: float = 300, components: int = 1, bits: int = 8, area: float = 93.5) -> ImageFacts:
    return ImageFacts(dpi_x=dpi, dpi_y=dpi, components=components, bits_per_component=bits, drawn_area=area)


def page(number: int, *images: ImageFacts, size: tuple[float, float] = LETTER) -> PageFacts:
    return PageFacts(number=number, width=size[0], height=size[1], images=images)


@pytest.mark.req("REQ-OCR-011")
@pytest.mark.parametrize(("dpi", "rejected"), [(300, False), (299.98, False), (450, False), (296, True), (200, True)])
def test_resolution_minimum_is_300_dpi(dpi: float, rejected: bool) -> None:
    verdict = judge_capture([page(1, scan(dpi=dpi))], fine_detail=False)
    expected = (Reason(ReasonCode.RESOLUTION_BELOW_MINIMUM, (1,)),) if rejected else ()
    assert verdict.reasons == expected


@pytest.mark.req("REQ-OCR-011")
@pytest.mark.parametrize(("dpi", "rejected"), [(600, False), (599.9, False), (300, True), (590, True)])
def test_fine_detail_raises_the_minimum_to_600_dpi(dpi: float, rejected: bool) -> None:
    verdict = judge_capture([page(1, scan(dpi=dpi))], fine_detail=True)
    assert bool(verdict.reasons) is rejected


@pytest.mark.req("REQ-OCR-011")
def test_the_lower_axis_decides_the_resolution() -> None:
    image = ImageFacts(dpi_x=300, dpi_y=150, components=1, bits_per_component=8, drawn_area=90)
    verdict = judge_capture([page(1, image)], fine_detail=False)
    assert verdict.reasons == (Reason(ReasonCode.RESOLUTION_BELOW_MINIMUM, (1,)),)


@pytest.mark.req("REQ-OCR-011")
@pytest.mark.req("REQ-OCR-012")
def test_a_small_logo_never_rejects_the_page() -> None:
    logo = scan(dpi=72, components=4, bits=1, area=1.5)
    page_with_logo = page(1, logo, scan(dpi=300, area=93.5))
    assert main_image(page_with_logo) == scan(dpi=300, area=93.5)
    assert judge_capture([page_with_logo], fine_detail=False).reasons == ()


@pytest.mark.req("REQ-OCR-012")
@pytest.mark.parametrize(
    ("components", "bits", "rejected"),
    [(1, 8, False), (3, 8, False), (1, 1, True), (3, 16, True), (4, 8, True), (1, 4, True)],
)
def test_color_mode_must_be_gray_8_bit_or_rgb_24_bit(components: int, bits: int, rejected: bool) -> None:
    verdict = judge_capture([page(1, scan(components=components, bits=bits))], fine_detail=False)
    expected = (Reason(ReasonCode.UNSUPPORTED_COLOR_MODE, (1,)),) if rejected else ()
    assert verdict.reasons == expected


@pytest.mark.req("REQ-OCR-013")
def test_a_landscape_page_is_rejected_and_a_square_one_is_not() -> None:
    pages = [page(1, scan(), size=(11.0, 8.5)), page(2, scan(), size=(8.5, 8.5))]
    assert judge_capture(pages, fine_detail=False).reasons == (Reason(ReasonCode.LANDSCAPE_PAGE, (1,)),)


@pytest.mark.req("REQ-OCR-014")
def test_a_page_without_image_is_reported_and_not_judged_on_resolution_or_color() -> None:
    verdict = judge_capture([page(1, scan()), page(2)], fine_detail=False)
    assert verdict.reasons == ()
    assert verdict.pages_without_image == (2,)


@pytest.mark.req("REQ-OCR-011")
@pytest.mark.req("REQ-OCR-012")
@pytest.mark.req("REQ-OCR-013")
def test_every_reason_is_reported_with_all_its_pages_in_order() -> None:
    pages = [
        page(3, scan(dpi=200, bits=1), size=(11.0, 8.5)),
        page(1, scan(dpi=200)),
        page(2, scan()),
    ]
    verdict = judge_capture(pages, fine_detail=False)
    assert verdict.reasons == (
        Reason(ReasonCode.RESOLUTION_BELOW_MINIMUM, (1, 3)),
        Reason(ReasonCode.UNSUPPORTED_COLOR_MODE, (3,)),
        Reason(ReasonCode.LANDSCAPE_PAGE, (3,)),
    )
