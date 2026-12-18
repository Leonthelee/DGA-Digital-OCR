import asyncio
import inspect
from pathlib import Path

import pytest
from structlog.testing import capture_logs

from src.domains.flows.canonical import result_sha256
from src.domains.flows.errors import NodeFailure
from src.domains.flows.models import RequestedMode, RunContext
from src.domains.vision.errors import (
    AnnotationRegistryUnavailableError,
    DetectionError,
    DeviceUnavailableError,
    ModelIntegrityError,
)
from src.domains.vision.models import AnnotationReason, AnnotationState, RawDetection, ReviewFlag, VisionClass
from src.domains.vision.nodes.vision_layout import VisionLayoutNode
from src.domains.vision.rules import annotations_payload
from tests.unit.domains.vision.fakes import (
    NOW,
    WEIGHTS,
    FakeAnnotations,
    FakeDetector,
    FakeRenderer,
    clock,
    page,
    vision_contract,
)

INPUT = Path("/work/job/input.pdf")
OUTPUT = Path("/work/job/output.pdf")
DETECTIONS = {
    1: (RawDetection("stamp", (12.34, 24.68, 56.78, 100.0), 0.9),),
    2: (RawDetection("table", (10.0, 20.0, 50.0, 100.0), 0.8),),
}


def _context(fine_detail: bool = False) -> RunContext:
    return RunContext(
        "5b1c7f0e-8f3a-4c64-9a46-0d3a2d1f5e11", "alice", INPUT, OUTPUT, "i" * 64, fine_detail,
        RequestedMode.AUTO, None, None, (),
    )  # fmt: skip


def _node(
    renderer: FakeRenderer | None = None,
    detector: FakeDetector | None = None,
    annotations: FakeAnnotations | None = None,
) -> tuple[VisionLayoutNode, FakeRenderer, FakeDetector, FakeAnnotations]:
    renderer = renderer or FakeRenderer([page(1), page(2)])
    detector = detector or FakeDetector(DETECTIONS)
    annotations = annotations or FakeAnnotations()
    return VisionLayoutNode(renderer, detector, annotations, clock), renderer, detector, annotations


@pytest.mark.req("REQ-VIS-001")
async def test_two_pages_are_annotated_flagged_hashed_and_saved_once() -> None:
    node, _, detector, annotations = _node()

    result = await node.run(vision_contract(), _context())

    assert result.ok
    assert result.payload == annotations_payload(annotations.saves[0].pages)
    assert [(entry.page, [region.klass for region in entry.regions]) for entry in annotations.saves[0].pages] == [
        (1, [VisionClass.STAMP]),
        (2, [VisionClass.TABLE]),
    ]
    assert len(detector.prepared) == 1
    assert len(annotations.saves) == 1
    saved = annotations.saves[0]
    assert saved.state == AnnotationState.COMPLETED
    assert saved.result_sha256 == result_sha256(result.payload)
    assert [page_.flags for page_ in saved.pages] == [
        (ReviewFlag.AUTHENTICITY_MARKS_PRESENT,),
        (ReviewFlag.FINE_DETAIL_SUGGESTED,),
    ]
    assert saved.pages[0].regions[0].klass == VisionClass.STAMP
    assert (saved.owner, saved.model_name, saved.weights_sha256, saved.device) == (
        "alice",
        "yolov8n-dga",
        WEIGHTS,
        "cpu",
    )
    assert (saved.created_at, saved.completed_at) == (NOW, NOW)


@pytest.mark.req("REQ-VIS-001")
async def test_a_job_sent_with_fine_detail_gets_no_fine_detail_flag() -> None:
    node, _, _, annotations = _node()

    await node.run(vision_contract(), _context(fine_detail=True))

    assert [page_.flags for page_ in annotations.saves[0].pages] == [(ReviewFlag.AUTHENTICITY_MARKS_PRESENT,), ()]


@pytest.mark.req("REQ-VIS-001", "REQ-VIS-002")
async def test_the_node_renders_the_input_at_the_contract_dpi_and_cannot_write_a_pdf() -> None:
    node, renderer, _, _ = _node()

    await node.run(vision_contract(params={"rasterDpi": 200}), _context())

    assert renderer.calls == [(INPUT, 200)]
    constructor = list(inspect.signature(VisionLayoutNode.__init__).parameters)[1:]
    assert constructor == ["renderer", "detector", "annotations", "clock"]  # no port that writes PDFs


@pytest.mark.req("REQ-VIS-007")
@pytest.mark.parametrize(
    ("detector", "renderer", "reason"),
    [
        (FakeDetector(prepare_error=ModelIntegrityError()), None, AnnotationReason.MODEL_INTEGRITY_FAILED),
        (FakeDetector(prepare_error=DeviceUnavailableError()), None, AnnotationReason.DEVICE_UNAVAILABLE),
        (FakeDetector(detect_error=DetectionError()), None, AnnotationReason.PROCESSING_ERROR),
        (None, FakeRenderer(error=OSError("unreadable")), AnnotationReason.PROCESSING_ERROR),
        (None, FakeRenderer(error=RuntimeError("renderer bug")), AnnotationReason.PROCESSING_ERROR),
    ],
    ids=["integrity", "device", "detection", "os-error", "unexpected"],
)
async def test_a_failure_is_saved_as_failed_with_its_reason(
    detector: FakeDetector | None, renderer: FakeRenderer | None, reason: AnnotationReason
) -> None:
    node, used_renderer, _, annotations = _node(renderer=renderer, detector=detector)

    result = await node.run(vision_contract(), _context())

    assert not result.ok
    assert [step_reason.code for step_reason in result.reasons] == [reason.value]
    assert result.payload == {"reason": reason.value}
    saved = annotations.saves[0]
    assert (saved.state, saved.reason, saved.pages, saved.result_sha256) == (AnnotationState.FAILED, reason, (), None)
    if reason in {AnnotationReason.MODEL_INTEGRITY_FAILED, AnnotationReason.DEVICE_UNAVAILABLE}:
        assert used_renderer.calls == []  # no page was rendered


@pytest.mark.req("REQ-VIS-007")
async def test_a_detector_that_outlives_the_contract_timeout_ends_with_timeout() -> None:
    async def forever() -> None:
        await asyncio.sleep(30)

    node, _, _, annotations = _node(detector=FakeDetector(sleep=forever))

    result = await node.run(vision_contract(timeout_seconds=1), _context())

    assert not result.ok
    assert annotations.saves[0].reason == AnnotationReason.TIMEOUT


@pytest.mark.req("REQ-VIS-007")
async def test_a_registry_that_cannot_save_escapes_as_a_node_failure() -> None:
    node, _, _, _ = _node(annotations=FakeAnnotations(save_error=AnnotationRegistryUnavailableError(5)))

    with pytest.raises(NodeFailure) as raised:
        await node.run(vision_contract(), _context())

    assert raised.value.code == "processingError"


@pytest.mark.req("REQ-VIS-013")
async def test_the_log_has_the_job_counts_and_hashes_and_no_boxes_or_bytes() -> None:
    node, _, _, _ = _node()
    contract = vision_contract()

    with capture_logs() as logs:
        await node.run(contract, _context())

    assert len(logs) == 1
    entry = logs[0]
    assert entry["job_id"] == "5b1c7f0e-8f3a-4c64-9a46-0d3a2d1f5e11"
    assert entry["state"] == "completed"
    assert entry["regions"] == {"stamp": 1, "table": 1}
    assert entry["weights_sha256"] == WEIGHTS
    assert entry["node_content_sha256"] == contract.content_sha256
    assert len(entry["result_sha256"]) == 64
    text = repr(logs)
    assert "0.1234" not in text  # a box value
    assert "0.2468" not in text
    assert "input.pdf" not in text
    assert "bytes" not in text
