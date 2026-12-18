"""Reads the annotations of one's own job (getVisionAnnotations, REQ-VIS-010, REQ-VIS-011)."""

from uuid import UUID

from src.domains.flows.errors import PinnedRunMissingError
from src.domains.flows.models import FlowRun, NodeKind, StepOutcome
from src.domains.flows.ports import ContractRegistry, RunRepository
from src.domains.vision.errors import AnnotationsNotFoundError
from src.domains.vision.models import AnnotationReason, Annotations, AnnotationState
from src.domains.vision.ports import AnnotationRepository


def _is_uuid(value: str) -> bool:
    try:
        UUID(value)
    except ValueError:
        return False
    return True


def _derived(run: FlowRun, state: AnnotationState, reason: AnnotationReason | None = None) -> Annotations:
    """An answer the service derives: it carries the job and none of the node's facts."""
    return Annotations(
        job_id=run.job_id,
        owner=run.owner,
        state=state,
        reason=reason,
        node_version=None,
        node_content_sha256=None,
        model_name=None,
        weights_sha256=None,
        device=None,
        pages=(),
        result_sha256=None,
        created_at=None,
        completed_at=None,
    )


class GetVisionAnnotations:
    def __init__(self, runs: RunRepository, registry: ContractRegistry, annotations: AnnotationRepository) -> None:
        self._runs = runs
        self._registry = registry
        self._annotations = annotations

    async def execute(self, owner: str, job_id: str) -> Annotations:
        run = await self._runs.get(job_id) if _is_uuid(job_id) else None
        if run is None or run.owner != owner:
            raise AnnotationsNotFoundError()  # the three cases share the answer on purpose (REQ-VIS-011)
        if not await self._flow_has_the_node(run):
            return _derived(run, AnnotationState.NOT_RUN)
        stored = await self._annotations.get(run.job_id)
        if stored is not None:
            return stored
        step = next((step for step in run.steps if step.kind == NodeKind.VISION_LAYOUT), None)
        if step is None:
            return _derived(run, AnnotationState.PENDING)
        if step.outcome == StepOutcome.SKIPPED:
            return _derived(run, AnnotationState.NOT_RUN)
        return _derived(run, AnnotationState.FAILED, AnnotationReason.PROCESSING_ERROR)  # it ran but saved nothing

    async def _flow_has_the_node(self, run: FlowRun) -> bool:
        flow = await self._registry.get_flow_version(run.flow_id, run.flow_version)
        if flow is None:
            raise PinnedRunMissingError(run.job_id)
        nodes = await self._registry.get_node_versions(flow.head)
        return any(node.kind == NodeKind.VISION_LAYOUT for node in nodes.values())
