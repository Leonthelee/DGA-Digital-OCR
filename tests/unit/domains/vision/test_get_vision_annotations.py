from dataclasses import replace

import pytest

from src.domains.flows.models import FlowRun, FlowState, NodeKind, RequestedMode, RunStep, Section, StepOutcome
from src.domains.vision.errors import AnnotationsNotFoundError
from src.domains.vision.models import AnnotationReason, Annotations, AnnotationState
from src.domains.vision.services.get_vision_annotations import GetVisionAnnotations
from tests.unit.domains.flows.fakes import (
    BOOTSTRAP_BRANCHES,
    BOOTSTRAP_TAIL,
    NOW,
    FakeRegistry,
    FakeRunRepository,
    refs,
    registry_with_bootstrap_nodes,
    stored_flow,
    stored_node,
)
from tests.unit.domains.vision.fakes import FakeAnnotations

JOB = "5b1c7f0e-8f3a-4c64-9a46-0d3a2d1f5e11"


def _registry(with_vision: bool) -> FakeRegistry:
    registry = registry_with_bootstrap_nodes()
    registry.nodes[("visionLayout", "1.0.0")] = stored_node("visionLayout", NodeKind.VISION_LAYOUT)
    head = refs("pdfInspect", "visionLayout", "modeRouter") if with_vision else refs("pdfInspect", "modeRouter")
    registry.flows[("ocrStandard", "1.0.0")] = replace(
        stored_flow("1.0.0", FlowState.ACTIVE), head=head, branches=BOOTSTRAP_BRANCHES, tail=BOOTSTRAP_TAIL
    )
    return registry


def _step(outcome: StepOutcome) -> RunStep:
    return RunStep(
        "visionLayout", NodeKind.VISION_LAYOUT, "1.0.0", "c" * 64, Section.HEAD, 1, outcome,
        None, None, None, NOW, NOW,
    )  # fmt: skip


async def _service(
    steps: tuple[RunStep, ...] = (), with_vision: bool = True, stored: Annotations | None = None
) -> GetVisionAnnotations:
    runs = FakeRunRepository()
    run = FlowRun(
        JOB, "alice", "ocrStandard", "1.0.0", "f" * 64, RequestedMode.AUTO, None, None, None, "i" * 64, None, ()
    )
    await runs.create(run)
    for step in steps:
        await runs.add_step(JOB, step)
    annotations = FakeAnnotations()
    if stored is not None:
        annotations.rows[JOB] = stored
    return GetVisionAnnotations(runs, _registry(with_vision), annotations)


def _completed() -> Annotations:
    return Annotations(
        JOB, "alice", AnnotationState.COMPLETED, None, "1.0.0", "c" * 64, "yolov8n-dga", "a" * 64, "cpu", (),
        "r" * 64, NOW, NOW,
    )  # fmt: skip


@pytest.mark.req("REQ-VIS-010")
async def test_a_stored_row_is_returned() -> None:
    stored = _completed()
    service = await _service(steps=(_step(StepOutcome.PASSED),), stored=stored)

    assert await service.execute("alice", JOB) == stored


@pytest.mark.req("REQ-VIS-010")
async def test_a_job_whose_flow_has_no_node_is_not_run() -> None:
    answer = await (await _service(with_vision=False)).execute("alice", JOB)

    assert (answer.job_id, answer.state, answer.pages) == (JOB, AnnotationState.NOT_RUN, ())
    assert (answer.model_name, answer.weights_sha256, answer.node_version, answer.result_sha256) == (None,) * 4


@pytest.mark.req("REQ-VIS-010")
async def test_a_skipped_step_is_not_run() -> None:
    answer = await (await _service(steps=(_step(StepOutcome.SKIPPED),))).execute("alice", JOB)

    assert answer.state == AnnotationState.NOT_RUN


@pytest.mark.req("REQ-VIS-010")
async def test_no_row_and_no_step_is_pending() -> None:
    answer = await (await _service()).execute("alice", JOB)

    assert (answer.state, answer.reason, answer.pages, answer.model_name) == (AnnotationState.PENDING, None, (), None)


@pytest.mark.req("REQ-VIS-010")
async def test_a_step_that_ran_without_a_row_is_failed_with_a_processing_error() -> None:
    answer = await (await _service(steps=(_step(StepOutcome.FLAGGED),))).execute("alice", JOB)

    assert (answer.state, answer.reason) == (AnnotationState.FAILED, AnnotationReason.PROCESSING_ERROR)


@pytest.mark.req("REQ-VIS-011")
@pytest.mark.parametrize(
    ("owner", "job_id"), [("mallory", JOB), ("alice", "8c0f6f8e-1b7e-4a55-8f0b-5e3c1f7a9b22"), ("alice", "x")]
)
async def test_a_stranger_an_unknown_job_and_a_malformed_id_get_the_same_answer(owner: str, job_id: str) -> None:
    service = await _service(stored=_completed())

    with pytest.raises(AnnotationsNotFoundError) as raised:
        await service.execute(owner, job_id)

    assert (raised.value.status, raised.value.code) == (404, "VIS-404-001")
