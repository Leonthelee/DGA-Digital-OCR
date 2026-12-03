"""The engine: runs the flow a job pinned, node by node, applying each node's failure policy (REQ-FLOW-011/012/021)."""

import asyncio
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime

from src.domains.flows.canonical import result_sha256
from src.domains.flows.errors import NodeFailure, PinnedRunMissingError
from src.domains.flows.models import (
    CompletedNode,
    FailurePolicy,
    FlowResult,
    FlowVerdict,
    FlowVersion,
    Mode,
    NodeContractVersion,
    NodeKind,
    NodeRef,
    NodeResult,
    RunContext,
    RunStep,
    Section,
    StepOutcome,
    StepReason,
)
from src.domains.flows.ports import ContractRegistry, FileHasher, NodeRunner, RunRepository

PROCESSING_ERROR = "processingError"
TIMEOUT = "timeout"
_STOPPING = {StepOutcome.REJECTED: FlowVerdict.REJECTED, StepOutcome.FAILED: FlowVerdict.FAILED}


@dataclass(frozen=True, slots=True)
class _Slot:
    ref: NodeRef
    section: Section
    position: int
    branch: Mode | None  # the mode whose branch holds the node; None for head and tail


def _slots(flow: FlowVersion) -> list[_Slot]:
    placed = [
        *((ref, Section.HEAD, None) for ref in flow.head),
        *((ref, Section.BRANCH, Mode.NORMALIZED) for ref in flow.branches.normalized),
        *((ref, Section.BRANCH, Mode.OLD_HANDWRITING) for ref in flow.branches.old_handwriting),
        *((ref, Section.TAIL, None) for ref in flow.tail),
    ]
    return [_Slot(ref, section, position, branch) for position, (ref, section, branch) in enumerate(placed)]


def _outcome(result: NodeResult, policy: FailurePolicy) -> StepOutcome:
    if result.ok:
        return StepOutcome.PASSED
    return {
        FailurePolicy.FLAG: StepOutcome.FLAGGED,
        FailurePolicy.REJECT: StepOutcome.REJECTED,
        FailurePolicy.FAIL: StepOutcome.FAILED,
    }[policy]


def _completed(node: NodeContractVersion, outcome: StepOutcome, result: NodeResult) -> CompletedNode:
    return CompletedNode(
        node_id=node.node_id,
        kind=node.kind,
        outcome=outcome,
        result=result,
        node_version=node.version,
        node_content_sha256=node.content_sha256,
        model_name=node.model.name if node.model else None,
        weights_sha256=node.model.weights_sha256 if node.model else None,
    )


def _skipped(node: NodeContractVersion, slot: _Slot) -> RunStep:
    return RunStep(
        node_id=node.node_id,
        kind=node.kind,
        node_version=node.version,
        node_content_sha256=node.content_sha256,
        section=slot.section,
        position=slot.position,
        outcome=StepOutcome.SKIPPED,
        input_sha256=None,
        output_sha256=None,
        result_sha256=None,
        started_at=None,
        ended_at=None,
    )


class RunFlow:
    def __init__(  # noqa: PLR0913  # one collaborator per port, plus the clock and the grace
        self,
        *,
        runs: RunRepository,
        registry: ContractRegistry,
        hasher: FileHasher,
        runners: Mapping[NodeKind, NodeRunner],
        clock: Callable[[], datetime],
        grace_seconds: float,
    ) -> None:
        self._runs = runs
        self._registry = registry
        self._hasher = hasher
        self._runners = runners
        self._clock = clock
        self._grace_seconds = grace_seconds

    async def execute(self, context: RunContext) -> FlowResult:
        flow, nodes = await self._pinned(context.job_id)
        slots = _slots(flow)
        ran: set[int] = set()
        stop: tuple[FlowVerdict, tuple[StepReason, ...]] | None = None
        for slot in slots:
            if slot.branch is not None and slot.branch != context.mode:
                continue
            node = nodes[slot.ref.node_id]
            context, outcome, reasons = await self._step(node, slot, context)
            ran.add(slot.position)
            if outcome in _STOPPING:
                stop = (_STOPPING[outcome], reasons)
                break
        for slot in slots:
            if slot.position not in ran:
                await self._runs.add_step(context.job_id, _skipped(nodes[slot.ref.node_id], slot))
        verdict, reasons = stop or (FlowVerdict.COMPLETED, ())
        output = context.output_sha256 if verdict == FlowVerdict.COMPLETED else None
        await self._runs.finish(context.job_id, output)
        return FlowResult(verdict, reasons, flow.flow_id, flow.version, context.mode, context.completed, output)

    async def _pinned(self, job_id: str) -> tuple[FlowVersion, dict[str, NodeContractVersion]]:
        """Exactly the versions the job pinned, never the currently active flow (REQ-FLOW-011)."""
        run = await self._runs.get(job_id)
        if run is None:
            raise PinnedRunMissingError(job_id)
        flow = await self._registry.get_flow_version(run.flow_id, run.flow_version)
        if flow is None:
            raise PinnedRunMissingError(job_id)
        refs = (*flow.head, *flow.branches.normalized, *flow.branches.old_handwriting, *flow.tail)
        return flow, await self._registry.get_node_versions(refs)

    async def _step(
        self, node: NodeContractVersion, slot: _Slot, context: RunContext
    ) -> tuple[RunContext, StepOutcome, tuple[StepReason, ...]]:
        started = self._clock()
        input_sha256 = context.output_sha256 or context.input_sha256
        result = await self._invoke(node, context)
        outcome = _outcome(result, node.on_failure)
        output_sha256 = None
        if result.ok and result.writes_output:
            output_sha256 = await self._hasher.hash_of(context.output_path)  # hashed once
            context = replace(context, output_sha256=output_sha256)
        if node.kind == NodeKind.MODE_ROUTER and outcome == StepOutcome.PASSED:
            context = await self._record_mode(context, result)
        step = RunStep(
            node_id=node.node_id,
            kind=node.kind,
            node_version=node.version,
            node_content_sha256=node.content_sha256,
            section=slot.section,
            position=slot.position,
            outcome=outcome,
            input_sha256=input_sha256,
            output_sha256=output_sha256,
            result_sha256=None if result.payload is None else result_sha256(result.payload),
            started_at=started,
            ended_at=self._clock(),
        )
        await self._runs.add_step(context.job_id, step)
        completed = (*context.completed, _completed(node, outcome, result))
        return replace(context, completed=completed), outcome, result.reasons

    async def _record_mode(self, context: RunContext, result: NodeResult) -> RunContext:
        if result.mode is None or result.mode_decided_by is None:
            return context  # unreachable: `_invoke` turns a router without a choice into a failure
        await self._runs.save_mode(
            context.job_id, result.mode, result.mode_decided_by, result.old_handwriting_page_share
        )
        return replace(context, mode=result.mode)

    async def _invoke(self, node: NodeContractVersion, context: RunContext) -> NodeResult:
        """A node's failure never escapes: a timeout or a `NodeFailure` becomes its result."""
        try:
            async with asyncio.timeout(node.timeout_seconds + self._grace_seconds):
                result = await self._runners[node.kind].run(node, context)
        except TimeoutError:
            return NodeResult(ok=False, reasons=(StepReason(TIMEOUT),))
        except NodeFailure as exc:
            return NodeResult(ok=False, reasons=(StepReason(exc.code or PROCESSING_ERROR),))
        if node.kind == NodeKind.MODE_ROUTER and result.ok and (result.mode is None or result.mode_decided_by is None):
            return NodeResult(ok=False, reasons=(StepReason(PROCESSING_ERROR),))  # a router that chose nothing
        return result
