import pytest

from src.domains.vision.models import RawDetection, Region, VisionClass
from src.domains.vision.rules import normalize_regions
from tests.unit.domains.vision.fakes import settings

pytestmark = pytest.mark.req("REQ-VIS-003")

WIDTH, HEIGHT = 1000, 2000


def _normalize(*detections: RawDetection, **changes: object) -> tuple[Region, ...]:
    return normalize_regions(detections, WIDTH, HEIGHT, settings(**changes))


def test_pixel_boxes_become_fractions_rounded_to_four_decimals() -> None:
    regions = _normalize(RawDetection("stamp", (100.0, 200.0, 333.33333, 1000.0), 0.91234))

    assert regions == (Region(VisionClass.STAMP, (0.1, 0.1, 0.3333, 0.5), 0.912),)


def test_a_box_beyond_the_page_is_clamped() -> None:
    regions = _normalize(RawDetection("table", (-50.0, -10.0, 1200.0, 2100.0), 0.5))

    assert regions[0].box == (0.0, 0.0, 1.0, 1.0)


def test_detections_the_contract_does_not_want_are_dropped() -> None:
    regions = _normalize(
        RawDetection("stamp", (0.0, 0.0, 100.0, 100.0), 0.2),  # below the 0.25 threshold
        RawDetection("seal", (0.0, 0.0, 100.0, 100.0), 0.9),  # not in the contract's classes
        RawDetection("coffee_stain", (0.0, 0.0, 100.0, 100.0), 0.9),  # not a class of the design
        RawDetection("table", (0.0, 0.0, 100.0, 100.0), 0.25),  # at the threshold: kept
        classes=frozenset({VisionClass.STAMP, VisionClass.TABLE}),
    )

    assert [region.klass for region in regions] == [VisionClass.TABLE]


@pytest.mark.parametrize(
    "box",
    [(10.0, 10.0, 10.0, 50.0), (10.0, 10.0, 50.0, 10.0), (50.0, 10.0, 10.0, 50.0), (1500.0, 10.0, 1600.0, 50.0)],
)
def test_a_box_that_is_not_a_box_after_rounding_is_dropped(box: tuple[float, float, float, float]) -> None:
    assert _normalize(RawDetection("stamp", box, 0.9)) == ()


def test_regions_are_sorted_by_class_then_top_then_left() -> None:
    regions = _normalize(
        RawDetection("damage", (0.0, 0.0, 10.0, 10.0), 0.9),
        RawDetection("stamp", (500.0, 200.0, 600.0, 300.0), 0.9),
        RawDetection("stamp", (100.0, 200.0, 200.0, 300.0), 0.9),
        RawDetection("stamp", (900.0, 100.0, 950.0, 150.0), 0.9),
        RawDetection("oldHandwriting", (0.0, 900.0, 10.0, 950.0), 0.9),
    )

    assert [(region.klass.value, region.box[1], region.box[0]) for region in regions] == [
        ("oldHandwriting", 0.45, 0.0),
        ("stamp", 0.05, 0.9),
        ("stamp", 0.1, 0.1),
        ("stamp", 0.1, 0.5),
        ("damage", 0.0, 0.0),
    ]
