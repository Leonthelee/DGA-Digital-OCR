"""Ports of the flows domain: the contract registry, the run records, the model store and the node runners."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Protocol

from src.domains.flows.models import (
    ContractState,
    Decision,
    FlowFilter,
    FlowRun,
    FlowState,
    FlowVersion,
    Mode,
    ModeDecidedBy,
    NodeContractVersion,
    NodeFilter,
    NodeRef,
    NodeResult,
    Page,
    PageRequest,
    RunContext,
    RunStep,
)


class TargetKind(StrEnum):
    """What a decision is about."""

    NODE = "node"
    FLOW = "flow"


@dataclass(frozen=True, slots=True)
class Replay:
    """What an earlier request with the same idempotency key stored."""

    request_sha256: str
    resource: NodeContractVersion | FlowVersion


class ContractRegistry(Protocol):
    """Node contract and flow versions. Every method raises `RegistryUnavailableError` when unreachable."""

    async def add_node_version(
        self, version: NodeContractVersion, idempotency_key: str, request_sha256: str
    ) -> None: ...

    async def get_node_version(self, node_id: str, version: str) -> NodeContractVersion | None: ...

    async def get_node_versions(self, refs: Sequence[NodeRef]) -> dict[str, NodeContractVersion]:
        """The versions referenced, by node id, in one query."""
        ...

    async def latest_node_version(self, node_id: str) -> NodeContractVersion | None:
        """The highest version of the node, in any state."""
        ...

    async def list_node_versions(self, filter: NodeFilter, page: PageRequest) -> Page[NodeContractVersion]:
        """Sorted by node id, then version descending (semantic, never textual)."""
        ...

    async def decide_node_version(
        self,
        node_id: str,
        version: str,
        decision: Decision,
        new_state: ContractState,
        idempotency_key: str,
        request_sha256: str,
    ) -> None:
        """Records the decision (its key and request hash make a replay answer the stored version)."""
        ...

    async def find_node_replay(self, author: str, idempotency_key: str) -> Replay | None: ...

    async def add_flow_version(self, version: FlowVersion, idempotency_key: str, request_sha256: str) -> None: ...

    async def get_flow_version(self, flow_id: str, version: str) -> FlowVersion | None: ...

    async def latest_flow_version(self, flow_id: str) -> FlowVersion | None: ...

    async def list_flow_versions(self, filter: FlowFilter, page: PageRequest) -> Page[FlowVersion]: ...

    async def active_flow(self, flow_id: str) -> FlowVersion | None: ...

    async def find_flow_replay(self, author: str, idempotency_key: str) -> Replay | None: ...

    async def decide_flow_version(  # noqa: PLR0913  # the decision, its target and its idempotency facts
        self,
        flow_id: str,
        version: str,
        decision: Decision,
        new_state: FlowState,
        supersede: str | None,
        idempotency_key: str,
        request_sha256: str,
    ) -> None:
        """Also marks the version `supersede` (the previously active one) superseded, in the same transaction."""
        ...

    async def find_decision_replay(
        self, target_kind: TargetKind, target: tuple[str, str], decider: str, idempotency_key: str
    ) -> Replay | None:
        """A decision already taken with this key; `target` is (node or flow id, version)."""
        ...

    async def active_flows_referencing(self, node_id: str, version: str) -> bool: ...


class RunRepository(Protocol):
    """The records of the flow runs and their steps."""

    async def create(self, run: FlowRun) -> None: ...

    async def get(self, job_id: str) -> FlowRun | None:
        """The run with its steps."""
        ...

    async def save_mode(self, job_id: str, mode: Mode, decided_by: ModeDecidedBy, share: float | None) -> None: ...

    async def add_step(self, job_id: str, step: RunStep) -> None: ...

    async def finish(self, job_id: str, output_sha256: str | None) -> None: ...


class ModelStore(Protocol):
    """The read-only store of weights and prompts, named by their SHA-256."""

    async def has_weights(self, sha256: str) -> bool: ...

    async def has_prompt(self, sha256: str) -> bool: ...

    def path_of(self, sha256: str) -> Path:
        """The weights file. Raises `FileNotFoundError` when absent."""
        ...

    def prompt_path_of(self, sha256: str) -> Path: ...

    def digest_of(self, weights_sha256: str) -> str:
        """The digest registered for the language model built from those weights. `FileNotFoundError` if none."""
        ...


class FileHasher(Protocol):
    """SHA-256 of a file."""

    async def hash_of(self, path: Path) -> str: ...


class NodeRunner(Protocol):
    """Runs one node kind. Returns a result for an expected failure; raises `NodeFailure` only for an unexpected one."""

    async def run(self, node: NodeContractVersion, context: RunContext) -> NodeResult: ...
