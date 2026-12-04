"""Rows to domain models and back. Enumerations are stored in lowercase snake_case (conventions.md rule 7)."""

import re
from collections.abc import Iterable, Sequence
from decimal import Decimal

from src.domains.flows.models import (
    ContractState,
    Decision,
    DecisionKind,
    Determinism,
    FailurePolicy,
    FlowBranches,
    FlowRun,
    FlowState,
    FlowVersion,
    Mode,
    ModeDecidedBy,
    ModelRef,
    NodeContractVersion,
    NodeKind,
    NodeRef,
    RequestedMode,
    RunStep,
    Section,
    StepOutcome,
)
from src.repositories.flows.orm_models import (
    ContractDecisionRow,
    FlowRunRow,
    FlowRunStepRow,
    FlowVersionNodeRow,
    FlowVersionRow,
    NodeContractVersionRow,
)

SECTION_HEAD = "head"
SECTION_NORMALIZED = "branch_normalized"
SECTION_OLD_HANDWRITING = "branch_old_handwriting"
SECTION_TAIL = "tail"


def to_snake(text: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", text).lower()


def to_camel(text: str) -> str:
    first, *rest = text.split("_")
    return first + "".join(part.capitalize() for part in rest)


def _decisions(rows: Iterable[ContractDecisionRow]) -> tuple[Decision | None, Decision | None]:
    """The approval or rejection, and the retirement, of one version."""
    decision = retirement = None
    for row in rows:
        recorded = Decision(DecisionKind(row.decision), row.decided_by, row.decided_at, row.comment)
        if recorded.decision == DecisionKind.RETIRED:
            retirement = recorded
        else:
            decision = recorded
    return decision, retirement


def node_row_to_model(row: NodeContractVersionRow, decisions: Iterable[ContractDecisionRow]) -> NodeContractVersion:
    decision, retirement = _decisions(decisions)
    model = None
    if row.model_name is not None and row.model_weights_sha256 is not None and row.model_license is not None:
        model = ModelRef(row.model_name, row.model_weights_sha256, row.model_license)
    return NodeContractVersion(
        node_id=row.node_id,
        kind=NodeKind(to_camel(row.kind)),
        version=row.version,
        state=ContractState(row.state),
        params=row.params,
        model=model,
        determinism=Determinism(row.seed, row.device, row.is_deterministic, row.raster_dpi),
        timeout_seconds=row.timeout_seconds,
        on_failure=FailurePolicy(row.on_failure),
        content_sha256=row.content_sha256,
        author=row.author,
        comment=row.comment,
        created_at=row.created_at,
        decision=decision,
        retirement=retirement,
    )


def _refs(nodes: Sequence[FlowVersionNodeRow], section: str) -> tuple[NodeRef, ...]:
    chosen = sorted((node for node in nodes if node.section == section), key=lambda node: node.position)
    return tuple(NodeRef(node.node_id, node.node_version) for node in chosen)


def flow_rows_to_model(
    row: FlowVersionRow, nodes: Sequence[FlowVersionNodeRow], decisions: Iterable[ContractDecisionRow]
) -> FlowVersion:
    decision, _ = _decisions(decisions)
    return FlowVersion(
        flow_id=row.flow_id,
        version=row.version,
        state=FlowState(row.state),
        head=_refs(nodes, SECTION_HEAD),
        branches=FlowBranches(_refs(nodes, SECTION_NORMALIZED), _refs(nodes, SECTION_OLD_HANDWRITING)),
        tail=_refs(nodes, SECTION_TAIL),
        content_sha256=row.content_sha256,
        author=row.author,
        comment=row.comment,
        created_at=row.created_at,
        decision=decision,
    )


def flow_node_rows(flow: FlowVersion) -> list[FlowVersionNodeRow]:
    sections = (
        (SECTION_HEAD, flow.head),
        (SECTION_NORMALIZED, flow.branches.normalized),
        (SECTION_OLD_HANDWRITING, flow.branches.old_handwriting),
        (SECTION_TAIL, flow.tail),
    )
    return [
        FlowVersionNodeRow(section=section, position=position, node_id=ref.node_id, node_version=ref.version)
        for section, refs in sections
        for position, ref in enumerate(refs)
    ]


def _share(value: Decimal | None) -> float | None:
    return None if value is None else float(value)


def step_row_to_model(row: FlowRunStepRow) -> RunStep:
    return RunStep(
        node_id=row.node_id,
        kind=NodeKind(to_camel(row.kind)),
        node_version=row.node_version,
        node_content_sha256=row.node_content_sha256,
        section=Section(row.section),
        position=row.position,
        outcome=StepOutcome(row.outcome),
        input_sha256=row.input_sha256,
        output_sha256=row.output_sha256,
        result_sha256=row.result_sha256,
        started_at=row.started_at,
        ended_at=row.ended_at,
    )


def run_rows_to_model(row: FlowRunRow, steps: Iterable[FlowRunStepRow]) -> FlowRun:
    return FlowRun(
        job_id=str(row.job_id),
        owner=row.owner,
        flow_id=row.flow_id,
        flow_version=row.flow_version,
        flow_content_sha256=row.flow_content_sha256,
        requested_mode=RequestedMode(to_camel(row.requested_mode)),
        mode=Mode(to_camel(row.mode)) if row.mode else None,
        mode_decided_by=ModeDecidedBy(row.mode_decided_by) if row.mode_decided_by else None,
        old_handwriting_page_share=_share(row.old_handwriting_page_share),
        input_sha256=row.input_sha256,
        output_sha256=row.output_sha256,
        steps=tuple(step_row_to_model(step) for step in sorted(steps, key=lambda step: step.position)),
    )
