import asyncio
from dataclasses import replace
from pathlib import Path

import pytest

from src.domains.flows.canonical import result_sha256
from src.domains.flows.errors import NodeFailure, PinnedRunMissingError
from src.domains.flows.models import (
    FlowState,
    FlowVerdict,
    JsonValue,
    Mode,
    ModeDecidedBy,
    NodeContractVersion,
    NodeKind,
    NodeResult,
    PinnedFlow,
    RequestedMode,
    RunContext,
    StepOutcome,
    StepReason,
)
from src.domains.flows.nodes.mode_router import ModeRouterNode
from src.domains.flows.services.run_flow import RunFlow
from src.domains.flows.services.start_flow_run import StartFlowRun
from tests.unit.domains.flows.fakes import (
    FakeRegistry,
    FakeRunRepository,
    clock,
    registry_with_bootstrap_nodes,
    stored_flow,
    stored_node,
)

JOB = "6b1f0e2a-3c4d-4e5f-8a9b-0c1d2e3f4a5b"
INPUT = "i" * 64
ROUTER_PARAMS: dict[str, JsonValue] = {
    "oldHandwritingPageShare": 0.3,
    "defaultMode": "normalized",
    "allowCallerMode": True,
}


class Hasher:
    async def hash_of(self, path: Path) -> str:
        return "h-" + path.name


class Passing:
    def __init__(self, payload: JsonValue = None, writes_output: bool = False) -> None:
        self.payload = payload
        self.writes_output = writes_output
        self.seen: list[RunContext] = []

    async def run(self, node: NodeContractVersion, context: RunContext) -> NodeResult:
        self.seen.append(context)
        return NodeResult(ok=True, payload=self.payload, writes_output=self.writes_output)


class Failing:
    async def run(self, node: NodeContractVersion, context: RunContext) -> NodeResult:
        return NodeResult(ok=False, reasons=(StepReason("resolutionBelowMinimum", (2,)),))


class Raising:
    async def run(self, node: NodeContractVersion, context: RunContext) -> NodeResult:
        raise NodeFailure("x")


class Sleeping:
    async def run(self, node: NodeContractVersion, context: RunContext) -> NodeResult:
        await asyncio.sleep(5)
        return NodeResult(ok=True)


def _registry() -> FakeRegistry:
    registry = registry_with_bootstrap_nodes()
    router = registry.nodes[("modeRouter", "1.0.0")]
    registry.nodes[("modeRouter", "1.0.0")] = replace(router, params=ROUTER_PARAMS)
    registry.flows[("ocrStandard", "1.0.0")] = stored_flow("1.0.0", FlowState.ACTIVE)
    return registry


def _runners(**overrides: object) -> dict[NodeKind, object]:
    runners: dict[NodeKind, object] = {kind: Passing() for kind in NodeKind}
    runners[NodeKind.MODE_ROUTER] = ModeRouterNode()
    runners[NodeKind.OCR] = Passing(payload={"pages": 2}, writes_output=True)
    runners.update({NodeKind(key): value for key, value in overrides.items()})
    return runners


def _context(requested: RequestedMode = RequestedMode.AUTO) -> RunContext:
    return RunContext(
        job_id=JOB,
        owner="alice",
        input_path=Path("input.pdf"),
        output_path=Path("output.pdf"),
        input_sha256=INPUT,
        fine_detail=False,
        requested_mode=requested,
        mode=None,
        output_sha256=None,
        completed=(),
    )


async def _run(
    registry: FakeRegistry,
    runners: dict[NodeKind, object],
    requested: RequestedMode = RequestedMode.AUTO,
    grace: float = 5,
) -> tuple[FakeRunRepository, object]:
    runs = FakeRunRepository()
    pinned = PinnedFlow(registry.flows[("ocrStandard", "1.0.0")], {})
    await StartFlowRun(runs, clock).execute(pinned, JOB, "alice", requested, INPUT)
    engine = RunFlow(
        runs=runs,
        registry=registry,
        hasher=Hasher(),
        runners=runners,  # type: ignore[arg-type]  # the test runners satisfy the NodeRunner protocol
        clock=clock,
        grace_seconds=grace,
    )
    return runs, await engine.execute(_context(requested))


def _outcomes(runs: FakeRunRepository) -> list[tuple[str, StepOutcome]]:
    return [(step.node_id, step.outcome) for step in sorted(runs.steps[JOB], key=lambda s: s.position)]


@pytest.mark.req("REQ-FLOW-012", "REQ-FLOW-021")
async def test_the_bootstrap_flow_completes_and_skips_the_other_branch() -> None:
    runs, result = await _run(_registry(), _runners())

    assert result.verdict == FlowVerdict.COMPLETED
    assert result.mode == Mode.NORMALIZED
    assert _outcomes(runs) == [
        ("pdfInspect", StepOutcome.PASSED),
        ("modeRouter", StepOutcome.PASSED),
        ("captureCheck", StepOutcome.PASSED),
        ("ocr", StepOutcome.PASSED),
        ("captureCheckOld", StepOutcome.SKIPPED),
        ("ocrOld", StepOutcome.SKIPPED),
        ("imageFingerprint", StepOutcome.PASSED),
        ("pdfaValidate", StepOutcome.PASSED),
        ("antivirusScan", StepOutcome.PASSED),
    ]
    assert [step.position for step in sorted(runs.steps[JOB], key=lambda s: s.position)] == list(range(9))
    assert runs.finished[JOB] == "h-output.pdf"
    assert result.output_sha256 == "h-output.pdf"


@pytest.mark.req("REQ-FLOW-012")
async def test_a_rejecting_node_stops_the_flow() -> None:
    runs, result = await _run(_registry(), _runners(captureCheck=Failing()))

    assert result.verdict == FlowVerdict.REJECTED
    assert result.reasons == (StepReason("resolutionBelowMinimum", (2,)),)
    assert ("captureCheck", StepOutcome.REJECTED) in _outcomes(runs)
    assert {outcome for node, outcome in _outcomes(runs) if node in {"ocr", "antivirusScan"}} == {StepOutcome.SKIPPED}
    assert runs.finished[JOB] is None


@pytest.mark.req("REQ-FLOW-012")
async def test_a_failing_node_fails_the_flow_and_a_flagging_one_does_not() -> None:
    _, failed = await _run(_registry(), _runners(ocr=Failing()))
    assert failed.verdict == FlowVerdict.FAILED

    registry = _registry()
    registry.nodes[("ocr", "1.0.0")] = stored_node("ocr", NodeKind.HTR)  # an htr contract has the flag policy
    runs, flagged = await _run(registry, _runners(htr=Failing()))
    assert flagged.verdict == FlowVerdict.COMPLETED
    assert ("ocr", StepOutcome.FLAGGED) in _outcomes(runs)


@pytest.mark.req("REQ-FLOW-012")
async def test_a_node_failure_and_a_timeout_become_reasons() -> None:
    _, raised = await _run(_registry(), _runners(pdfaValidate=Raising()))
    assert (raised.verdict, raised.reasons) == (FlowVerdict.FAILED, (StepReason("x"),))

    registry = _registry()
    node = registry.nodes[("antivirusScan", "1.0.0")]
    registry.nodes[("antivirusScan", "1.0.0")] = replace(node, timeout_seconds=1)
    _, timed_out = await _run(registry, _runners(antivirusScan=Sleeping()), grace=0)
    assert (timed_out.verdict, timed_out.reasons) == (FlowVerdict.FAILED, (StepReason("timeout"),))


@pytest.mark.req("REQ-FLOW-011")
async def test_the_engine_runs_exactly_the_pinned_versions() -> None:
    registry = _registry()
    newer_ocr = replace(stored_node("ocr", NodeKind.OCR, version="2.0.0"), content_sha256="9" * 64)
    registry.nodes[("ocr", "2.0.0")] = newer_ocr
    registry.flows[("ocrStandard", "2.0.0")] = stored_flow("2.0.0", FlowState.ACTIVE)
    pinned_ocr = registry.nodes[("ocr", "1.0.0")]

    runs, result = await _run(registry, _runners())

    ocr_step = next(step for step in runs.steps[JOB] if step.node_id == "ocr")
    assert (ocr_step.node_version, ocr_step.node_content_sha256) == ("1.0.0", pinned_ocr.content_sha256)
    assert (result.flow_id, result.flow_version) == ("ocrStandard", "1.0.0")


@pytest.mark.req("REQ-FLOW-022", "REQ-FLOW-021")
async def test_the_requested_mode_is_kept_when_the_router_decides() -> None:
    registry = _registry()
    router = registry.nodes[("modeRouter", "1.0.0")]
    registry.nodes[("modeRouter", "1.0.0")] = replace(router, params={**ROUTER_PARAMS, "allowCallerMode": False})
    registry.nodes[("pdfInspect", "1.0.0")] = stored_node("pdfInspect", NodeKind.VISION_LAYOUT)
    pages: JsonValue = [{"page": 1, "regions": [{"class": "typewritten"}]}]

    runs, result = await _run(
        registry, _runners(visionLayout=Passing(payload=pages)), requested=RequestedMode.OLD_HANDWRITING
    )

    run = runs.runs[JOB]
    assert result.mode == Mode.NORMALIZED
    assert (run.requested_mode, run.mode, run.mode_decided_by) == (
        RequestedMode.OLD_HANDWRITING,
        Mode.NORMALIZED,
        ModeDecidedBy.ROUTER,
    )


@pytest.mark.req("REQ-FLOW-012")
async def test_step_hashes() -> None:
    runs, _ = await _run(_registry(), _runners())

    steps = {step.node_id: step for step in runs.steps[JOB]}
    assert steps["captureCheck"].input_sha256 == INPUT
    assert steps["ocr"].input_sha256 == INPUT
    assert steps["ocr"].output_sha256 == "h-output.pdf"
    assert steps["ocr"].result_sha256 == result_sha256({"pages": 2})
    assert steps["imageFingerprint"].input_sha256 == "h-output.pdf"
    assert steps["pdfInspect"].result_sha256 is None
    assert steps["ocrOld"].input_sha256 is None


async def test_a_job_without_a_pinned_run_is_an_inconsistency() -> None:
    engine = RunFlow(
        runs=FakeRunRepository(),
        registry=_registry(),
        hasher=Hasher(),
        runners={},
        clock=clock,
        grace_seconds=5,
    )
    with pytest.raises(PinnedRunMissingError):
        await engine.execute(_context())

