"""Fakes of the vision ports and builders for the tests of the domain."""

from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

from src.domains.flows.models import Determinism, JsonValue, ModelRef, NodeContractVersion, NodeKind
from src.domains.vision.models import Annotations, DetectorSettings, RawDetection, RenderedPage
from tests.unit.domains.flows.defaults import DEFAULT_PARAMS
from tests.unit.domains.flows.fakes import NOW, stored_node

WEIGHTS = "a" * 64


def vision_contract(
    *, device: str = "cpu", timeout_seconds: int = 60, params: dict[str, JsonValue] | None = None
) -> NodeContractVersion:
    node = stored_node("visionLayout", NodeKind.VISION_LAYOUT)
    return replace(
        node,
        params={**DEFAULT_PARAMS[NodeKind.VISION_LAYOUT], **(params or {})},
        model=ModelRef("yolov8n-dga", WEIGHTS, "AGPL-3.0"),
        determinism=Determinism(seed=7, device=device, deterministic=True, raster_dpi=None),
        timeout_seconds=timeout_seconds,
    )


def settings(**changes: Any) -> DetectorSettings:
    return replace(DetectorSettings.from_contract(vision_contract()), **changes)


def page(number: int = 1, width: int = 100, height: int = 200) -> RenderedPage:
    return RenderedPage(number, width, height, bytes(width * height * 3))


class FakeRenderer:
    def __init__(self, pages: list[RenderedPage] | None = None, error: Exception | None = None) -> None:
        self.pages = pages or []
        self.error = error
        self.calls: list[tuple[Path, int]] = []

    async def render(self, path: Path, dpi: int) -> AsyncIterator[RenderedPage]:
        self.calls.append((path, dpi))
        if self.error is not None:
            raise self.error
        for rendered in self.pages:
            yield rendered


class FakeDetector:
    def __init__(
        self,
        by_page: dict[int, tuple[RawDetection, ...]] | None = None,
        prepare_error: Exception | None = None,
        detect_error: Exception | None = None,
        sleep: Callable[[], Awaitable[None]] | None = None,
    ) -> None:
        self.by_page = by_page or {}
        self.prepare_error = prepare_error
        self.detect_error = detect_error
        self.sleep = sleep
        self.prepared: list[DetectorSettings] = []

    async def prepare(self, settings: DetectorSettings) -> None:
        if self.prepare_error is not None:
            raise self.prepare_error
        self.prepared.append(settings)

    async def detect(self, page: RenderedPage, settings: DetectorSettings) -> tuple[RawDetection, ...]:
        if self.sleep is not None:
            await self.sleep()
        if self.detect_error is not None:
            raise self.detect_error
        return self.by_page.get(page.page, ())


class FakeAnnotations:
    def __init__(self, save_error: Exception | None = None) -> None:
        self.rows: dict[str, Annotations] = {}
        self.saves: list[Annotations] = []
        self.save_error = save_error

    async def save(self, annotations: Annotations) -> None:
        if self.save_error is not None:
            raise self.save_error
        self.saves.append(annotations)
        self.rows.setdefault(annotations.job_id, annotations)

    async def get(self, job_id: str) -> Annotations | None:
        return self.rows.get(job_id)


def clock() -> datetime:
    return NOW
