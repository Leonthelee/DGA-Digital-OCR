from collections.abc import Callable
from datetime import datetime

from src.core.errors import FieldIssue
from src.core.logging import get_logger
from src.domains.flows.composition import check_composition
from src.domains.flows.contracts import (
    MAX_COMMENT_LENGTH,
    NODE_ID_PATTERN,
    compare_versions,
    flow_content_sha256,
    is_valid_version,
)
from src.domains.flows.errors import (
    IdempotencyConflictError,
    InvalidFieldError,
    InvalidFlowError,
    VersionNotNewerError,
)
from src.domains.flows.models import ContractState, FlowState, FlowVersion, NewFlow, NodeKind
from src.domains.flows.ports import ContractRegistry
from src.domains.flows.services.request_hashes import flow_request_sha256

_log = get_logger("flows")


def _field_issues(new: NewFlow) -> list[FieldIssue]:
    issues = []
    if not NODE_ID_PATTERN.match(new.flow_id):
        issues.append(FieldIssue("/flowId", "must match ^[a-z][a-zA-Z0-9]{1,39}$"))
    if not is_valid_version(new.version):
        issues.append(FieldIssue("/version", "must be MAJOR.MINOR.PATCH without leading zeros"))
    if new.comment is None or not 1 <= len(new.comment) <= MAX_COMMENT_LENGTH:
        issues.append(FieldIssue("/comment", f"must have 1 to {MAX_COMMENT_LENGTH} characters"))
    lists = {
        "/head": new.head,
        "/branches/normalized": new.branches.normalized,
        "/branches/oldHandwriting": new.branches.old_handwriting,
        "/tail": new.tail,
    }
    issues.extend(FieldIssue(pointer, "must not be empty") for pointer, refs in lists.items() if not refs)
    return issues


class CreateFlowVersion:
    """Proposes a new version of a flow, in `draft` (createFlowVersion)."""

    def __init__(self, registry: ContractRegistry, clock: Callable[[], datetime]) -> None:
        self._registry = registry
        self._clock = clock

    async def execute(self, author: str, idempotency_key: str, new: NewFlow) -> FlowVersion:
        request_sha256 = flow_request_sha256(new)
        replay = await self._registry.find_flow_replay(author, idempotency_key)
        if replay is not None:  # REQ-FLOW-004
            if replay.request_sha256 != request_sha256 or not isinstance(replay.resource, FlowVersion):
                raise IdempotencyConflictError()
            return replay.resource
        issues = _field_issues(new)
        if issues:
            raise InvalidFieldError(issues)
        kinds = await self._resolve(new)
        broken = check_composition(new, kinds)
        if broken:
            raise InvalidFlowError(broken)  # REQ-FLOW-006
        latest = await self._registry.latest_flow_version(new.flow_id)
        if latest is not None and compare_versions(new.version, latest.version) <= 0:
            raise VersionNotNewerError()  # REQ-FLOW-003
        version = FlowVersion(
            flow_id=new.flow_id,
            version=new.version,
            state=FlowState.DRAFT,
            head=new.head,
            branches=new.branches,
            tail=new.tail,
            content_sha256=flow_content_sha256(new.flow_id, new.version, new.head, new.branches, new.tail),
            author=author,
            comment=new.comment,
            created_at=self._clock(),
            decision=None,
        )
        await self._registry.add_flow_version(version, idempotency_key, request_sha256)
        _log.info(
            "flow_version_created",
            flow_id=version.flow_id,
            version=version.version,
            content_sha256=version.content_sha256,
            author=author,
        )
        return version

    async def _resolve(self, new: NewFlow) -> dict[str, NodeKind]:
        """The kind of every referenced node; a missing or retired version breaks the flow (REQ-FLOW-019)."""
        refs = (*new.head, *new.branches.normalized, *new.branches.old_handwriting, *new.tail)
        kinds = {}
        for ref in refs:
            node = await self._registry.get_node_version(ref.node_id, ref.version)
            if node is None:
                raise InvalidFlowError(f"node {ref.node_id} version {ref.version} does not exist")
            if node.state == ContractState.RETIRED:
                raise InvalidFlowError(f"node {ref.node_id} version {ref.version} is retired")
            kinds[ref.node_id] = node.kind
        return kinds
