"""The `visionLayout` node: finds handwriting, stamps, tables and other regions on every page (REQ-VIS-001)."""

import asyncio
from collections import Counter
from collections.abc import Callable
from datetime import datetime

from src.core.logging import get_logger
from src.domains.flows.canonical import result_sha256
from src.domains.flows.errors import NodeFailure
from src.domains.flows.models import NodeContractVersion, NodeResult, RunContext, StepReason
from src.domains.vision.errors import (
    AnnotationRegistryUnavailableError,
    DeviceUnavailableError,
    ModelIntegrityError,
)
from src.domains.vision.models import (
    AnnotationReason,
    Annotations,
    AnnotationState,
    DetectorSettings,
    PageAnnotation,
)
from src.domains.vision.ports import AnnotationRepository, Detector, PageRenderer
from src.domains.vision.rules import annotations_payload, normalize_regions, review_flags

_log = get_logger("vision")


class VisionLayoutNode:
    """Implements `flows.ports.NodeRunner`. It has no port that writes PDFs: it cannot change the job's file."""

    def __init__(
        self,
        renderer: PageRenderer,
        detector: Detector,
        annotations: AnnotationRepository,
        clock: Callable[[], datetime],
    ) -> None:
        self._renderer = renderer
        self._detector = detector
        self._annotations = annotations
        self._clock = clock

    async def run(self, node: NodeContractVersion, context: RunContext) -> NodeResult:
        settings = DetectorSettings.from_contract(node)
        started = self._clock()
        try:
            async with asyncio.timeout(node.timeout_seconds):  # the node owns its timeout so it can record it
                pages = await self._annotate(settings, context)
        except ModelIntegrityError:
            return await self._fail(node, context, settings, started, AnnotationReason.MODEL_INTEGRITY_FAILED)
        except DeviceUnavailableError:
            return await self._fail(node, context, settings, started, AnnotationReason.DEVICE_UNAVAILABLE)
        except TimeoutError:
            return await self._fail(node, context, settings, started, AnnotationReason.TIMEOUT)
        except Exception:  # noqa: BLE001  # boundary: DetectionError, OSError or any failure of the page pipeline (REQ-VIS-007)
            return await self._fail(node, context, settings, started, AnnotationReason.PROCESSING_ERROR)
        payload = annotations_payload(pages)
        digest = result_sha256(payload)
        stored = self._record(node, context, settings, started, AnnotationState.COMPLETED, None, pages, digest)
        await self._save(stored)
        return NodeResult(ok=True, payload=payload)

    async def _annotate(self, settings: DetectorSettings, context: RunContext) -> tuple[PageAnnotation, ...]:
        await self._detector.prepare(settings)
        pages: list[PageAnnotation] = []
        async for rendered in self._renderer.render(context.input_path, settings.raster_dpi):
            detections = await self._detector.detect(rendered, settings)
            regions = normalize_regions(detections, rendered.width, rendered.height, settings)
            pages.append(PageAnnotation(rendered.page, regions, review_flags(regions, context.fine_detail)))
        return tuple(pages)

    async def _fail(  # noqa: PLR0913  # the facts of the contract and the run that the stored failure repeats
        self,
        node: NodeContractVersion,
        context: RunContext,
        settings: DetectorSettings,
        started: datetime,
        reason: AnnotationReason,
    ) -> NodeResult:
        stored = self._record(node, context, settings, started, AnnotationState.FAILED, reason, (), None)
        await self._save(stored)
        return NodeResult(ok=False, reasons=(StepReason(reason.value),), payload={"reason": reason.value})

    def _record(  # noqa: PLR0913  # one row of the annotations: every field comes from a different source
        self,
        node: NodeContractVersion,
        context: RunContext,
        settings: DetectorSettings,
        started: datetime,
        state: AnnotationState,
        reason: AnnotationReason | None,
        pages: tuple[PageAnnotation, ...],
        digest: str | None,
    ) -> Annotations:
        return Annotations(
            job_id=context.job_id,
            owner=context.owner,
            state=state,
            reason=reason,
            node_version=node.version,
            node_content_sha256=node.content_sha256,
            model_name=settings.model_name,
            weights_sha256=settings.weights_sha256,
            device=settings.device,
            pages=pages,
            result_sha256=digest,
            created_at=started,
            completed_at=self._clock(),
        )

    async def _save(self, stored: Annotations) -> None:
        try:
            await self._annotations.save(stored)
        except AnnotationRegistryUnavailableError as exc:
            raise NodeFailure(AnnotationReason.PROCESSING_ERROR.value) from exc
        # Never an image, a box or a file name (REQ-VIS-013).
        _log.info(
            "vision_annotations_saved",
            job_id=stored.job_id,
            state=stored.state.value,
            reason=stored.reason.value if stored.reason else None,
            regions=dict(Counter(region.klass.value for page in stored.pages for region in page.regions)),
            node_content_sha256=stored.node_content_sha256,
            weights_sha256=stored.weights_sha256,
            result_sha256=stored.result_sha256,
        )
