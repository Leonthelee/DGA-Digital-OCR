"""Models of the flows domain: node contracts, flows, and the runs that execute them. No framework here."""

import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path

type JsonValue = str | int | float | bool | None | list[JsonValue] | dict[str, JsonValue]


class NodeKind(StrEnum):
    PDF_INSPECT = "pdfInspect"
    VISION_LAYOUT = "visionLayout"
    MODE_ROUTER = "modeRouter"
    CAPTURE_CHECK = "captureCheck"
    OCR = "ocr"
    HTR = "htr"
    AI_ANALYSIS = "aiAnalysis"
    IMAGE_FINGERPRINT = "imageFingerprint"
    PDFA_VALIDATE = "pdfaValidate"
    ANTIVIRUS_SCAN = "antivirusScan"


class ContractState(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"
    REJECTED = "rejected"
    RETIRED = "retired"


class FlowState(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    SUPERSEDED = "superseded"
    REJECTED = "rejected"


class FailurePolicy(StrEnum):
    REJECT = "reject"
    FAIL = "fail"
    FLAG = "flag"


class StepOutcome(StrEnum):
    PASSED = "passed"
    FLAGGED = "flagged"
    REJECTED = "rejected"
    FAILED = "failed"
    SKIPPED = "skipped"


class Mode(StrEnum):
    NORMALIZED = "normalized"
    OLD_HANDWRITING = "oldHandwriting"


class RequestedMode(StrEnum):
    AUTO = "auto"
    NORMALIZED = "normalized"
    OLD_HANDWRITING = "oldHandwriting"


class ModeDecidedBy(StrEnum):
    CALLER = "caller"
    ROUTER = "router"
    DEFAULT = "default"


class Section(StrEnum):
    HEAD = "head"
    BRANCH = "branch"
    TAIL = "tail"


class DecisionKind(StrEnum):
    APPROVED = "approved"
    REJECTED = "rejected"
    RETIRED = "retired"


# ---- contracts ----------------------------------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class ModelRef:
    name: str
    weights_sha256: str
    license: str


@dataclass(frozen=True, slots=True)
class Determinism:
    seed: int
    device: str  # "cpu" or "cuda"
    deterministic: bool
    raster_dpi: int | None


@dataclass(frozen=True, slots=True)
class Decision:
    decision: DecisionKind
    decided_by: str
    decided_at: datetime
    comment: str | None


@dataclass(frozen=True, slots=True)
class NodeContractVersion:
    node_id: str
    kind: NodeKind
    version: str
    state: ContractState
    params: Mapping[str, JsonValue]
    model: ModelRef | None
    determinism: Determinism | None
    timeout_seconds: int
    on_failure: FailurePolicy
    content_sha256: str
    author: str
    comment: str | None
    created_at: datetime
    decision: Decision | None
    retirement: Decision | None


@dataclass(frozen=True, slots=True)
class NewNodeContract:
    """What the caller sends to create a node contract version."""

    node_id: str
    kind: NodeKind
    version: str
    params: Mapping[str, JsonValue]
    model: ModelRef | None
    determinism: Determinism | None
    timeout_seconds: int
    comment: str | None


@dataclass(frozen=True, slots=True)
class NodeRef:
    node_id: str
    version: str


@dataclass(frozen=True, slots=True)
class FlowBranches:
    normalized: tuple[NodeRef, ...]
    old_handwriting: tuple[NodeRef, ...]


@dataclass(frozen=True, slots=True)
class FlowVersion:
    flow_id: str
    version: str
    state: FlowState
    head: tuple[NodeRef, ...]
    branches: FlowBranches
    tail: tuple[NodeRef, ...]
    content_sha256: str
    author: str
    comment: str | None
    created_at: datetime
    decision: Decision | None


@dataclass(frozen=True, slots=True)
class NewFlow:
    flow_id: str
    version: str
    head: tuple[NodeRef, ...]
    branches: FlowBranches
    tail: tuple[NodeRef, ...]
    comment: str | None


@dataclass(frozen=True, slots=True)
class NewDecision:
    decision: DecisionKind
    comment: str | None


# ---- listings -----------------------------------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class PageRequest:
    page: int
    size: int


@dataclass(frozen=True, slots=True)
class Page[T]:
    items: tuple[T, ...]
    page: int
    size: int
    total: int

    @property
    def pages(self) -> int:
        return math.ceil(self.total / self.size) if self.total else 0


@dataclass(frozen=True, slots=True)
class NodeFilter:
    node: str | None = None
    kind: NodeKind | None = None
    state: ContractState | None = None


@dataclass(frozen=True, slots=True)
class FlowFilter:
    flow: str | None = None
    state: FlowState | None = None


# ---- runs ---------------------------------------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class StepReason:
    """A reason of a step. The code is the node domain's own string; `flows` never interprets it."""

    code: str
    pages: tuple[int, ...] = ()


@dataclass(frozen=True, slots=True)
class NodeResult:
    ok: bool
    reasons: tuple[StepReason, ...] = ()
    payload: JsonValue = None  # canonical-JSON value; the step's result_sha256 is its hash
    writes_output: bool = False
    mode: Mode | None = None
    mode_decided_by: ModeDecidedBy | None = None
    old_handwriting_page_share: float | None = None


@dataclass(frozen=True, slots=True)
class CompletedNode:
    """A node that ran, with the contract facts later consumers need without reading the registry again."""

    node_id: str
    kind: NodeKind
    outcome: StepOutcome
    result: NodeResult
    node_version: str
    node_content_sha256: str
    model_name: str | None
    weights_sha256: str | None


def _first_of(completed: tuple[CompletedNode, ...], kind: NodeKind) -> CompletedNode | None:
    return next((node for node in completed if node.kind == kind), None)


@dataclass(frozen=True, slots=True)
class RunContext:
    job_id: str
    owner: str
    input_path: Path
    output_path: Path
    input_sha256: str
    fine_detail: bool
    requested_mode: RequestedMode
    mode: Mode | None
    output_sha256: str | None
    completed: tuple[CompletedNode, ...]

    def first_of(self, kind: NodeKind) -> CompletedNode | None:
        return _first_of(self.completed, kind)


@dataclass(frozen=True, slots=True)
class RunStep:
    node_id: str
    kind: NodeKind
    node_version: str
    node_content_sha256: str
    section: Section
    position: int
    outcome: StepOutcome
    input_sha256: str | None  # None for a node that did not run
    output_sha256: str | None
    result_sha256: str | None
    started_at: datetime | None
    ended_at: datetime | None


@dataclass(frozen=True, slots=True)
class FlowRun:
    job_id: str
    owner: str
    flow_id: str
    flow_version: str
    flow_content_sha256: str
    requested_mode: RequestedMode
    mode: Mode | None
    mode_decided_by: ModeDecidedBy | None
    old_handwriting_page_share: float | None
    input_sha256: str
    output_sha256: str | None
    steps: tuple[RunStep, ...]


@dataclass(frozen=True, slots=True)
class PinnedFlow:
    flow: FlowVersion
    nodes: Mapping[str, NodeContractVersion]  # by node id


class FlowVerdict(StrEnum):
    COMPLETED = "completed"
    REJECTED = "rejected"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class FlowResult:
    verdict: FlowVerdict
    reasons: tuple[StepReason, ...]
    flow_id: str
    flow_version: str
    mode: Mode | None
    completed: tuple[CompletedNode, ...]
    output_sha256: str | None

    def first_of(self, kind: NodeKind) -> CompletedNode | None:
        return _first_of(self.completed, kind)
