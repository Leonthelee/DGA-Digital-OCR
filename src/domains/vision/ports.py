"""Ports of the vision domain: the annotation records, the page renderer and the detector."""

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Protocol

from src.domains.vision.models import Annotations, DetectorSettings, RawDetection, RenderedPage


class AnnotationRepository(Protocol):
    """Raises `AnnotationRegistryUnavailableError` when the registry is unreachable."""

    async def save(self, annotations: Annotations) -> None:
        """Inserts the annotations; there is one per job, a second save for the same job is ignored."""
        ...

    async def get(self, job_id: str) -> Annotations | None: ...


class PageRenderer(Protocol):
    def render(self, path: Path, dpi: int) -> AsyncIterator[RenderedPage]:
        """The pages as displayed (after `/Rotate`), one at a time."""
        ...


class Detector(Protocol):
    async def prepare(self, settings: DetectorSettings) -> None:
        """Verifies the weights hash, checks the device, loads the model and applies the determinism settings.

        Raises `ModelIntegrityError` or `DeviceUnavailableError`.
        """
        ...

    async def detect(self, page: RenderedPage, settings: DetectorSettings) -> tuple[RawDetection, ...]:
        """Raises `DetectionError`."""
        ...
