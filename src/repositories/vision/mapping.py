"""Annotations to rows and back. Enumerations are stored in lowercase snake_case (conventions.md rule 7)."""

import re
from collections.abc import Sequence
from decimal import Decimal
from itertools import groupby
from uuid import UUID

from src.domains.vision.models import (
    AnnotationReason,
    Annotations,
    AnnotationState,
    PageAnnotation,
    Region,
    ReviewFlag,
    VisionClass,
)
from src.repositories.vision.orm_models import VisionAnnotationRow, VisionPageRow, VisionRegionRow


def to_snake(text: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", text).lower()


def to_camel(text: str) -> str:
    first, *rest = text.split("_")
    return first + "".join(part.capitalize() for part in rest)


def _decimal(value: float) -> Decimal:
    return Decimal(str(value))  # the shortest decimal of the float, never its binary expansion


def _required[T](value: T | None, name: str) -> T:
    if value is None:
        raise ValueError(f"annotations to store need {name}")
    return value


def annotation_values(annotations: Annotations) -> dict[str, object]:
    """The columns of `vision_annotations`; only `completed` and `failed` annotations are stored."""
    return {
        "job_id": UUID(annotations.job_id),
        "owner": annotations.owner,
        "state": annotations.state.value,
        "reason": to_snake(annotations.reason.value) if annotations.reason else None,
        "node_version": _required(annotations.node_version, "node_version"),
        "node_content_sha256": _required(annotations.node_content_sha256, "node_content_sha256"),
        "model_name": _required(annotations.model_name, "model_name"),
        "weights_sha256": _required(annotations.weights_sha256, "weights_sha256"),
        "device": _required(annotations.device, "device"),
        "result_sha256": annotations.result_sha256,
        "created_at": _required(annotations.created_at, "created_at"),
        "completed_at": _required(annotations.completed_at, "completed_at"),
    }


def page_rows(annotation_id: int, pages: Sequence[PageAnnotation]) -> list[VisionPageRow]:
    return [
        VisionPageRow(
            vision_annotation_id=annotation_id,
            page=page.page,
            flags=[to_snake(flag.value) for flag in page.flags],
        )
        for page in pages
    ]


def region_rows(annotation_id: int, pages: Sequence[PageAnnotation]) -> list[VisionRegionRow]:
    return [
        VisionRegionRow(
            vision_annotation_id=annotation_id,
            page=page.page,
            region_class=to_snake(region.klass.value),
            left=_decimal(region.box[0]),
            top=_decimal(region.box[1]),
            right=_decimal(region.box[2]),
            bottom=_decimal(region.box[3]),
            confidence=_decimal(region.confidence),
            position=position,
        )
        for page in pages
        for position, region in enumerate(page.regions)
    ]


def _region(row: VisionRegionRow) -> Region:
    return Region(
        VisionClass(to_camel(row.region_class)),
        (float(row.left), float(row.top), float(row.right), float(row.bottom)),
        float(row.confidence),
    )


def rows_to_annotations(row: VisionAnnotationRow) -> Annotations:
    """Needs the rows of `pages` and `regions` loaded; pages by number, regions in their stored position."""
    ordered = sorted(row.regions, key=lambda region: (region.page, region.position))
    by_page = {page: tuple(_region(region) for region in group) for page, group in groupby(ordered, lambda r: r.page)}
    pages = tuple(
        PageAnnotation(page.page, by_page.get(page.page, ()), tuple(ReviewFlag(to_camel(flag)) for flag in page.flags))
        for page in sorted(row.pages, key=lambda page: page.page)
    )
    return Annotations(
        job_id=str(row.job_id),
        owner=row.owner,
        state=AnnotationState(row.state),
        reason=AnnotationReason(to_camel(row.reason)) if row.reason else None,
        node_version=row.node_version,
        node_content_sha256=row.node_content_sha256,
        model_name=row.model_name,
        weights_sha256=row.weights_sha256,
        device=row.device,
        pages=pages,
        result_sha256=row.result_sha256,
        created_at=row.created_at,
        completed_at=row.completed_at,
    )
