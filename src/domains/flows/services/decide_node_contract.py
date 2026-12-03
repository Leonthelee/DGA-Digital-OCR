from collections.abc import Callable
from datetime import datetime

from src.core.errors import FieldIssue
from src.core.logging import get_logger
from src.domains.flows.contracts import MAX_COMMENT_LENGTH, MODEL_KINDS
from src.domains.flows.errors import (
    AuthorCannotDecideError,
    IdempotencyConflictError,
    InvalidFieldError,
    NodeInUseError,
    VersionNotFoundError,
    WeightsNotFoundError,
    WrongStateError,
)
from src.domains.flows.models import ContractState, Decision, DecisionKind, NewDecision, NodeContractVersion, NodeKind
from src.domains.flows.ports import ContractRegistry, ModelStore, TargetKind
from src.domains.flows.services.request_hashes import decision_request_sha256

_log = get_logger("flows")

_NEEDED_STATE = {
    DecisionKind.APPROVED: ContractState.DRAFT,
    DecisionKind.REJECTED: ContractState.DRAFT,
    DecisionKind.RETIRED: ContractState.APPROVED,
}
_NEW_STATE = {
    DecisionKind.APPROVED: ContractState.APPROVED,
    DecisionKind.REJECTED: ContractState.REJECTED,
    DecisionKind.RETIRED: ContractState.RETIRED,
}


def check_comment(comment: str | None) -> None:
    if comment is None or not 1 <= len(comment) <= MAX_COMMENT_LENGTH:
        raise InvalidFieldError([FieldIssue("/comment", f"must have 1 to {MAX_COMMENT_LENGTH} characters")])


class DecideNodeContractVersion:
    """Approves, rejects or retires a node contract version, by someone other than its author."""

    def __init__(self, registry: ContractRegistry, models: ModelStore, clock: Callable[[], datetime]) -> None:
        self._registry = registry
        self._models = models
        self._clock = clock

    async def execute(  # noqa: PLR0913  # the decider, the key, the target and the decision
        self, decider: str, idempotency_key: str, node_id: str, version: str, decision: NewDecision
    ) -> NodeContractVersion:
        check_comment(decision.comment)
        request_sha256 = decision_request_sha256(decision)
        replay = await self._registry.find_decision_replay(
            TargetKind.NODE, (node_id, version), decider, idempotency_key
        )
        if replay is not None:
            if replay.request_sha256 != request_sha256 or not isinstance(replay.resource, NodeContractVersion):
                raise IdempotencyConflictError()
            return replay.resource
        node = await self._registry.get_node_version(node_id, version)
        if node is None:
            raise VersionNotFoundError()
        if decider == node.author:
            raise AuthorCannotDecideError()  # four eyes, also to retire (REQ-FLOW-019)
        if node.state != _NEEDED_STATE[decision.decision]:
            raise WrongStateError()  # REQ-FLOW-009
        if decision.decision == DecisionKind.APPROVED:
            await self._check_files(node)  # REQ-FLOW-007
        if decision.decision == DecisionKind.RETIRED and await self._registry.active_flows_referencing(
            node_id, version
        ):
            raise NodeInUseError()
        recorded = Decision(decision.decision, decider, self._clock(), decision.comment)
        await self._registry.decide_node_version(
            node_id, version, recorded, _NEW_STATE[decision.decision], idempotency_key, request_sha256
        )
        _log.info(
            "node_contract_decided",
            node_id=node_id,
            version=version,
            content_sha256=node.content_sha256,
            decided_by=decider,
            decision=decision.decision.value,
        )
        stored = await self._registry.get_node_version(node_id, version)
        if stored is None:
            raise VersionNotFoundError()  # unreachable: nothing is ever deleted (REQ-FLOW-020)
        return stored

    async def _check_files(self, node: NodeContractVersion) -> None:
        if node.kind not in MODEL_KINDS:
            return
        if node.model is None or not await self._models.has_weights(node.model.weights_sha256):
            raise WeightsNotFoundError()
        prompt = node.params.get("promptSha256")
        if node.kind == NodeKind.AI_ANALYSIS and not (
            isinstance(prompt, str) and await self._models.has_prompt(prompt)
        ):
            raise WeightsNotFoundError()
