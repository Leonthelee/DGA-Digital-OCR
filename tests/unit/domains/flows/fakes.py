"""In-memory fakes of the flows ports, shared by the service tests."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from src.domains.flows.contracts import ON_FAILURE, parse_version
from src.domains.flows.models import (
    ContractState,
    Decision,
    DecisionKind,
    Determinism,
    FlowBranches,
    FlowFilter,
    FlowRun,
    FlowState,
    FlowVersion,
    Mode,
    ModeDecidedBy,
    NodeContractVersion,
    NodeFilter,
    NodeKind,
    NodeRef,
    Page,
    PageRequest,
    RunStep,
)
from src.domains.flows.ports import Replay, TargetKind

NOW = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)


def clock() -> datetime:
    return NOW


class FakeRegistry:
    def __init__(self) -> None:
        self.nodes: dict[tuple[str, str], NodeContractVersion] = {}
        self.flows: dict[tuple[str, str], FlowVersion] = {}
        self.node_keys: dict[tuple[str, str], tuple[str, tuple[str, str]]] = {}
        self.flow_keys: dict[tuple[str, str], tuple[str, tuple[str, str]]] = {}
        self.decision_keys: dict[tuple[TargetKind, tuple[str, str], str, str], str] = {}
        self.flow_decisions: list[tuple[str, str, FlowState, str | None]] = []

    # nodes
    async def add_node_version(self, version: NodeContractVersion, idempotency_key: str, request_sha256: str) -> None:
        self.nodes[(version.node_id, version.version)] = version
        self.node_keys[(version.author, idempotency_key)] = (request_sha256, (version.node_id, version.version))

    async def get_node_version(self, node_id: str, version: str) -> NodeContractVersion | None:
        return self.nodes.get((node_id, version))

    async def get_node_versions(self, refs: Sequence[NodeRef]) -> dict[str, NodeContractVersion]:
        return {
            ref.node_id: self.nodes[(ref.node_id, ref.version)]
            for ref in refs
            if (ref.node_id, ref.version) in self.nodes
        }

    async def latest_node_version(self, node_id: str) -> NodeContractVersion | None:
        versions = [node for (nid, _), node in self.nodes.items() if nid == node_id]
        return max(versions, key=lambda node: parse_version(node.version), default=None)

    async def list_node_versions(self, filter: NodeFilter, page: PageRequest) -> Page[NodeContractVersion]:
        items = tuple(
            node
            for node in self.nodes.values()
            if (filter.node is None or node.node_id == filter.node)
            and (filter.kind is None or node.kind == filter.kind)
            and (filter.state is None or node.state == filter.state)
        )
        return Page(items=items, page=page.page, size=page.size, total=len(items))

    async def decide_node_version(
        self,
        node_id: str,
        version: str,
        decision: Decision,
        new_state: ContractState,
        idempotency_key: str,
        request_sha256: str,
    ) -> None:
        node = self.nodes[(node_id, version)]
        if decision.decision == DecisionKind.RETIRED:
            self.nodes[(node_id, version)] = replace(node, state=new_state, retirement=decision)
        else:
            self.nodes[(node_id, version)] = replace(node, state=new_state, decision=decision)
        self.decision_keys[(TargetKind.NODE, (node_id, version), decision.decided_by, idempotency_key)] = request_sha256

    async def find_node_replay(self, author: str, idempotency_key: str) -> Replay | None:
        found = self.node_keys.get((author, idempotency_key))
        return Replay(found[0], self.nodes[found[1]]) if found else None

    # flows
    async def add_flow_version(self, version: FlowVersion, idempotency_key: str, request_sha256: str) -> None:
        self.flows[(version.flow_id, version.version)] = version
        self.flow_keys[(version.author, idempotency_key)] = (request_sha256, (version.flow_id, version.version))

    async def get_flow_version(self, flow_id: str, version: str) -> FlowVersion | None:
        return self.flows.get((flow_id, version))

    async def latest_flow_version(self, flow_id: str) -> FlowVersion | None:
        versions = [flow for (fid, _), flow in self.flows.items() if fid == flow_id]
        return max(versions, key=lambda flow: parse_version(flow.version), default=None)

    async def list_flow_versions(self, filter: FlowFilter, page: PageRequest) -> Page[FlowVersion]:
        items = tuple(
            flow
            for flow in self.flows.values()
            if (filter.flow is None or flow.flow_id == filter.flow)
            and (filter.state is None or flow.state == filter.state)
        )
        return Page(items=items, page=page.page, size=page.size, total=len(items))

    async def active_flow(self, flow_id: str) -> FlowVersion | None:
        return next(
            (flow for flow in self.flows.values() if flow.flow_id == flow_id and flow.state == FlowState.ACTIVE), None
        )

    async def find_flow_replay(self, author: str, idempotency_key: str) -> Replay | None:
        found = self.flow_keys.get((author, idempotency_key))
        return Replay(found[0], self.flows[found[1]]) if found else None

    async def decide_flow_version(  # noqa: PLR0913
        self,
        flow_id: str,
        version: str,
        decision: Decision,
        new_state: FlowState,
        supersede: str | None,
        idempotency_key: str,
        request_sha256: str,
    ) -> None:
        self.flow_decisions.append((flow_id, version, new_state, supersede))
        if supersede is not None:
            self.flows[(flow_id, supersede)] = replace(self.flows[(flow_id, supersede)], state=FlowState.SUPERSEDED)
        self.flows[(flow_id, version)] = replace(self.flows[(flow_id, version)], state=new_state, decision=decision)
        self.decision_keys[(TargetKind.FLOW, (flow_id, version), decision.decided_by, idempotency_key)] = request_sha256

    async def find_decision_replay(
        self, target_kind: TargetKind, target: tuple[str, str], decider: str, idempotency_key: str
    ) -> Replay | None:
        found = self.decision_keys.get((target_kind, target, decider, idempotency_key))
        if found is None:
            return None
        resource = self.nodes[target] if target_kind == TargetKind.NODE else self.flows[target]
        return Replay(found, resource)

    async def active_flows_referencing(self, node_id: str, version: str) -> bool:
        wanted = NodeRef(node_id, version)
        return any(
            wanted in (*flow.head, *flow.branches.normalized, *flow.branches.old_handwriting, *flow.tail)
            for flow in self.flows.values()
            if flow.state == FlowState.ACTIVE
        )


class FakeModelStore:
    def __init__(self, weights: set[str] | None = None, prompts: set[str] | None = None) -> None:
        self.weights = weights or set()
        self.prompts = prompts or set()

    async def has_weights(self, sha256: str) -> bool:
        return sha256 in self.weights

    async def has_prompt(self, sha256: str) -> bool:
        return sha256 in self.prompts

    def path_of(self, sha256: str) -> Path:
        if sha256 not in self.weights:
            raise FileNotFoundError(sha256)
        return Path(f"/models/{sha256}.pt")

    def prompt_path_of(self, sha256: str) -> Path:
        return Path(f"/models/{sha256}.txt")

    def digest_of(self, weights_sha256: str) -> str:
        raise FileNotFoundError(weights_sha256)


def stored_node(
    node_id: str,
    kind: NodeKind,
    state: ContractState = ContractState.APPROVED,
    version: str = "1.0.0",
    author: str = "migration",
) -> NodeContractVersion:
    return NodeContractVersion(
        node_id=node_id,
        kind=kind,
        version=version,
        state=state,
        params={},
        model=None,
        determinism=Determinism(seed=0, device="cpu", deterministic=True, raster_dpi=None),
        timeout_seconds=1800,
        on_failure=ON_FAILURE[kind],
        content_sha256="c" * 64,
        author=author,
        comment="stored",
        created_at=NOW,
        decision=None,
        retirement=None,
    )


BOOTSTRAP_NODES = {
    "pdfInspect": NodeKind.PDF_INSPECT,
    "modeRouter": NodeKind.MODE_ROUTER,
    "captureCheck": NodeKind.CAPTURE_CHECK,
    "ocr": NodeKind.OCR,
    "captureCheckOld": NodeKind.CAPTURE_CHECK,
    "ocrOld": NodeKind.OCR,
    "imageFingerprint": NodeKind.IMAGE_FINGERPRINT,
    "pdfaValidate": NodeKind.PDFA_VALIDATE,
    "antivirusScan": NodeKind.ANTIVIRUS_SCAN,
}


def refs(*ids: str) -> tuple[NodeRef, ...]:
    return tuple(NodeRef(node_id, "1.0.0") for node_id in ids)


BOOTSTRAP_BRANCHES = FlowBranches(refs("captureCheck", "ocr"), refs("captureCheckOld", "ocrOld"))
BOOTSTRAP_HEAD = refs("pdfInspect", "modeRouter")
BOOTSTRAP_TAIL = refs("imageFingerprint", "pdfaValidate", "antivirusScan")


def registry_with_bootstrap_nodes() -> FakeRegistry:
    registry = FakeRegistry()
    for node_id, kind in BOOTSTRAP_NODES.items():
        registry.nodes[(node_id, "1.0.0")] = stored_node(node_id, kind)
    return registry


def stored_flow(version: str, state: FlowState, author: str = "alice") -> FlowVersion:
    return FlowVersion(
        flow_id="ocrStandard",
        version=version,
        state=state,
        head=BOOTSTRAP_HEAD,
        branches=BOOTSTRAP_BRANCHES,
        tail=BOOTSTRAP_TAIL,
        content_sha256="f" * 64,
        author=author,
        comment="stored",
        created_at=NOW,
        decision=None,
    )


class FakeRunRepository:
    """Records every call; `get` answers the run with the steps added so far."""

    def __init__(self) -> None:
        self.runs: dict[str, FlowRun] = {}
        self.steps: dict[str, list[RunStep]] = {}
        self.modes: list[tuple[str, Mode, ModeDecidedBy, float | None]] = []
        self.finished: dict[str, str | None] = {}

    async def create(self, run: FlowRun) -> None:
        self.runs.setdefault(run.job_id, run)
        self.steps.setdefault(run.job_id, [])

    async def get(self, job_id: str) -> FlowRun | None:
        run = self.runs.get(job_id)
        if run is None:
            return None
        return replace(run, steps=tuple(sorted(self.steps[job_id], key=lambda step: step.position)))

    async def save_mode(self, job_id: str, mode: Mode, decided_by: ModeDecidedBy, share: float | None) -> None:
        self.modes.append((job_id, mode, decided_by, share))
        self.runs[job_id] = replace(
            self.runs[job_id], mode=mode, mode_decided_by=decided_by, old_handwriting_page_share=share
        )

    async def add_step(self, job_id: str, step: RunStep) -> None:
        self.steps[job_id].append(step)

    async def finish(self, job_id: str, output_sha256: str | None) -> None:
        self.finished[job_id] = output_sha256
        self.runs[job_id] = replace(self.runs[job_id], output_sha256=output_sha256)
