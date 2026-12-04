from collections.abc import Callable
from datetime import datetime

from src.core.errors import FieldIssue
from src.core.logging import get_logger
from src.domains.flows.errors import (
    AuthorCannotDecideError,
    FlowReferencesUnapprovedNodeError,
    IdempotencyConflictError,
    InvalidFieldError,
    VersionNotFoundError,
    WrongStateError,
)
from src.domains.flows.models import ContractState, Decision, DecisionKind, FlowState, FlowVersion, NewDecision
from src.domains.flows.ports import ContractRegistry, TargetKind
from src.domains.flows.services.decide_node_contract import check_comment
from src.domains.flows.services.request_hashes import decision_request_sha256

_log = get_logger("flows")


class DecideFlowVersion:
    """Approves (activates) or rejects a flow version, by someone other than its author (createFlowDecision)."""

    def __init__(self, registry: ContractRegistry, clock: Callable[[], datetime]) -> None:
        self._registry = registry
        self._clock = clock

    async def execute(  # noqa: PLR0913  # the decider, the key, the target and the decision
        self, decider: str, idempotency_key: str, flow_id: str, version: str, decision: NewDecision
    ) -> FlowVersion:
        if decision.decision == DecisionKind.RETIRED:
            raise InvalidFieldError([FieldIssue("/decision", "a flow version is approved or rejected")])
        check_comment(decision.comment)
        request_sha256 = decision_request_sha256(decision)
        replay = await self._registry.find_decision_replay(
            TargetKind.FLOW, (flow_id, version), decider, idempotency_key
        )
        if replay is not None:
            if replay.request_sha256 != request_sha256 or not isinstance(replay.resource, FlowVersion):
                raise IdempotencyConflictError()
            return replay.resource
        flow = await self._registry.get_flow_version(flow_id, version)
        if flow is None:
            raise VersionNotFoundError()
        if decider == flow.author:
            raise AuthorCannotDecideError()
        if flow.state != FlowState.DRAFT:
            raise WrongStateError()  # REQ-FLOW-009
        recorded = Decision(decision.decision, decider, self._clock(), decision.comment)
        if decision.decision == DecisionKind.APPROVED:
            await self._check_nodes_approved(flow)
            active = await self._registry.active_flow(flow_id)
            supersede = active.version if active is not None else None
            await self._registry.decide_flow_version(
                flow_id, version, recorded, FlowState.ACTIVE, supersede, idempotency_key, request_sha256
            )  # REQ-FLOW-010: one transaction
        else:
            await self._registry.decide_flow_version(
                flow_id, version, recorded, FlowState.REJECTED, None, idempotency_key, request_sha256
            )
        _log.info(
            "flow_version_decided",
            flow_id=flow_id,
            version=version,
            content_sha256=flow.content_sha256,
            decided_by=decider,
            decision=decision.decision.value,
        )
        stored = await self._registry.get_flow_version(flow_id, version)
        if stored is None:
            raise VersionNotFoundError()  # unreachable: nothing is ever deleted (REQ-FLOW-020)
        return stored

    async def _check_nodes_approved(self, flow: FlowVersion) -> None:
        refs = (*flow.head, *flow.branches.normalized, *flow.branches.old_handwriting, *flow.tail)
        nodes = await self._registry.get_node_versions(refs)
        for ref in refs:
            node = nodes.get(ref.node_id)
            if node is None or node.version != ref.version or node.state != ContractState.APPROVED:
                raise FlowReferencesUnapprovedNodeError()
