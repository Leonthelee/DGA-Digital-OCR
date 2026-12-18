from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from src.domains.vision.models import (
    AnnotationReason,
    Annotations,
    AnnotationState,
    PageAnnotation,
    Region,
    ReviewFlag,
    VisionClass,
)
from src.repositories.vision.mapping import (
    annotation_values,
    page_rows,
    region_rows,
    rows_to_annotations,
    to_camel,
    to_snake,
)
from src.repositories.vision.orm_models import VisionAnnotationRow

pytestmark = pytest.mark.req("REQ-VIS-010")

AT = datetime(2026, 12, 3, tzinfo=UTC)
PAGES = (
    PageAnnotation(
        1,
        (
            Region(VisionClass.OLD_HANDWRITING, (0.1, 0.2, 0.5, 0.6), 0.875),
            Region(VisionClass.STAMP, (0.0001, 0.7, 0.9999, 1.0), 0.25),
        ),
        (ReviewFlag.AUTHENTICITY_MARKS_PRESENT, ReviewFlag.HANDWRITING_PRESENT),
    ),
    PageAnnotation(2, (), (ReviewFlag.FINE_DETAIL_SUGGESTED,)),
)


def _annotations(**changes: object) -> Annotations:
    values: dict[str, object] = {
        "job_id": str(uuid4()),
        "owner": "alice",
        "state": AnnotationState.COMPLETED,
        "reason": None,
        "node_version": "1.0.0",
        "node_content_sha256": "c" * 64,
        "model_name": "yolov8n-dga",
        "weights_sha256": "a" * 64,
        "device": "cpu",
        "pages": PAGES,
        "result_sha256": "r" * 64,
        "created_at": AT,
        "completed_at": AT,
    }
    return Annotations(**{**values, **changes})  # type: ignore[arg-type]  # the test overrides typed fields


def _row(annotations: Annotations) -> VisionAnnotationRow:
    values = annotation_values(annotations)
    row = VisionAnnotationRow(**values)
    row.pages = page_rows(1, annotations.pages)
    row.regions = region_rows(1, annotations.pages)
    return row


@pytest.mark.parametrize(
    ("camel", "snake"),
    [
        ("oldHandwriting", "old_handwriting"),
        ("handwriting", "handwriting"),
        ("authenticityMarksPresent", "authenticity_marks_present"),
    ],
)
def test_case_conversions_go_both_ways(camel: str, snake: str) -> None:
    assert to_snake(camel) == snake
    assert to_camel(snake) == camel


def test_regions_are_stored_in_snake_case_with_their_position_inside_the_page() -> None:
    rows = region_rows(7, PAGES)

    assert [(row.page, row.region_class, row.position) for row in rows] == [
        (1, "old_handwriting", 0),
        (1, "stamp", 1),
    ]
    assert (rows[0].left, rows[0].confidence) == (Decimal("0.1"), Decimal("0.875"))
    assert rows[1].left == Decimal("0.0001")


def test_pages_keep_their_flags_in_snake_case_even_without_regions() -> None:
    assert [(row.page, row.flags) for row in page_rows(7, PAGES)] == [
        (1, ["authenticity_marks_present", "handwriting_present"]),
        (2, ["fine_detail_suggested"]),
    ]


def test_a_completed_annotation_survives_the_round_trip() -> None:
    annotations = _annotations()

    assert rows_to_annotations(_row(annotations)) == annotations


def test_a_failed_annotation_keeps_its_reason_in_snake_case() -> None:
    annotations = _annotations(
        state=AnnotationState.FAILED,
        reason=AnnotationReason.MODEL_INTEGRITY_FAILED,
        pages=(),
        result_sha256=None,
    )

    assert annotation_values(annotations)["reason"] == "model_integrity_failed"
    assert rows_to_annotations(_row(annotations)) == annotations


def test_reading_orders_pages_by_number_and_regions_by_stored_position() -> None:
    row = _row(_annotations())
    row.pages.reverse()
    row.regions.reverse()

    read = rows_to_annotations(row)

    assert [page.page for page in read.pages] == [1, 2]
    assert [region.klass for region in read.pages[0].regions] == [VisionClass.OLD_HANDWRITING, VisionClass.STAMP]


def test_annotations_without_the_node_facts_are_not_storable() -> None:
    with pytest.raises(ValueError, match="model_name"):
        annotation_values(_annotations(model_name=None))
