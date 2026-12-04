from collections.abc import Callable
from datetime import datetime

from src.core.errors import FieldIssue
from src.core.logging import get_logger
from src.domains.flows.contracts import ON_FAILURE, compare_versions, node_content_sha256, validate_new_contract
from src.domains.flows.errors import IdempotencyConflictError, InvalidFieldError, VersionNotNewerError
from src.domains.flows.models import ContractState, NewNodeContract, NodeContractVersion
from src.domains.flows.ports import ContractRegistry
from src.domains.flows.services.request_hashes import node_request_sha256

_log = get_logger("flows")


class CreateNodeContractVersion:
    """Proposes a new version of a node contract, in `draft` (createNodeContractVersion)."""

    def __init__(self, registry: ContractRegistry, max_timeout_seconds: int, clock: Callable[[], datetime]) -> None:
        self._registry = registry
        self._max_timeout_seconds = max_timeout_seconds
        self._clock = clock

    async def execute(self, author: str, idempotency_key: str, new: NewNodeContract) -> NodeContractVersion:
        request_sha256 = node_request_sha256(new)
        replay = await self._registry.find_node_replay(author, idempotency_key)
        if replay is not None:  # REQ-FLOW-004
            if replay.request_sha256 != request_sha256 or not isinstance(replay.resource, NodeContractVersion):
                raise IdempotencyConflictError()
            return replay.resource
        params = validate_new_contract(new, self._max_timeout_seconds)
        latest = await self._registry.latest_node_version(new.node_id)
        if latest is not None:
            if latest.kind != new.kind:
                raise InvalidFieldError([FieldIssue("/kind", f"node {new.node_id} is of kind {latest.kind.value}")])
            if compare_versions(new.version, latest.version) <= 0:
                raise VersionNotNewerError()  # REQ-FLOW-003
        on_failure = ON_FAILURE[new.kind]  # REQ-FLOW-001: never from the body
        version = NodeContractVersion(
            node_id=new.node_id,
            kind=new.kind,
            version=new.version,
            state=ContractState.DRAFT,
            params=params,
            model=new.model,
            determinism=new.determinism,
            timeout_seconds=new.timeout_seconds,
            on_failure=on_failure,
            content_sha256=node_content_sha256(
                new.node_id,
                new.kind,
                new.version,
                params,
                new.model,
                new.determinism,
                new.timeout_seconds,
                on_failure,
            ),
            author=author,
            comment=new.comment,
            created_at=self._clock(),
            decision=None,
            retirement=None,
        )
        await self._registry.add_node_version(version, idempotency_key, request_sha256)
        _log.info(
            "node_contract_created",
            node_id=version.node_id,
            version=version.version,
            content_sha256=version.content_sha256,
            author=author,
        )
        return version
