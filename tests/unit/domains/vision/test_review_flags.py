import pytest

from src.domains.vision.models import Region, ReviewFlag, VisionClass
from src.domains.vision.rules import review_flags

pytestmark = pytest.mark.req("REQ-VIS-004")


def _regions(*classes: VisionClass) -> list[Region]:
    return [Region(klass, (0.1, 0.1, 0.2, 0.2), 0.9) for klass in classes]


@pytest.mark.parametrize(
    ("classes", "flag"),
    [
        ((VisionClass.HANDWRITING,), ReviewFlag.HANDWRITING_PRESENT),
        ((VisionClass.OLD_HANDWRITING,), ReviewFlag.HANDWRITING_PRESENT),
        ((VisionClass.TABLE,), ReviewFlag.FINE_DETAIL_SUGGESTED),
        ((VisionClass.DRAWING,), ReviewFlag.FINE_DETAIL_SUGGESTED),
        ((VisionClass.DAMAGE,), ReviewFlag.DAMAGE_PRESENT),
        ((VisionClass.STAMP,), ReviewFlag.AUTHENTICITY_MARKS_PRESENT),
        ((VisionClass.SEAL,), ReviewFlag.AUTHENTICITY_MARKS_PRESENT),
        ((VisionClass.SIGNATURE,), ReviewFlag.AUTHENTICITY_MARKS_PRESENT),
    ],
)
def test_each_rule_alone(classes: tuple[VisionClass, ...], flag: ReviewFlag) -> None:
    assert review_flags(_regions(*classes), fine_detail=False) == (flag,)


def test_fine_detail_is_not_suggested_when_the_job_already_has_it() -> None:
    assert review_flags(_regions(VisionClass.TABLE, VisionClass.DRAWING), fine_detail=True) == ()


def test_typewritten_text_raises_no_flag_and_an_empty_page_none() -> None:
    assert review_flags(_regions(VisionClass.TYPEWRITTEN), fine_detail=False) == ()
    assert review_flags([], fine_detail=False) == ()


def test_several_rules_together_are_sorted_by_value_without_repeats() -> None:
    regions = _regions(VisionClass.STAMP, VisionClass.SEAL, VisionClass.HANDWRITING, VisionClass.TABLE)

    assert review_flags(regions, fine_detail=False) == (
        ReviewFlag.AUTHENTICITY_MARKS_PRESENT,
        ReviewFlag.FINE_DETAIL_SUGGESTED,
        ReviewFlag.HANDWRITING_PRESENT,
    )
