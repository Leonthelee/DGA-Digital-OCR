"""HTTP representations of the flows contract (specs/design/flows/openapi.yaml): camelCase, as the DGA contracts."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from src.domains.flows.models import (
    Decision,
    DecisionKind,
    Determinism,
    FlowBranches,
    FlowRun,
    FlowVersion,
    ModelRef,
    NewDecision,
    NewFlow,
    NewNodeContract,
    NodeContractVersion,
    NodeKind,
    NodeRef,
    Page,
    RunStep,
)

ID_PATTERN = r"^[a-z][a-zA-Z0-9]{1,39}$"
SEMVER_PATTERN = r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$"
SHA256_PATTERN = r"^[0-9a-f]{64}$"

NodeKindValue = Literal[
    "pdfInspect",
    "visionLayout",
    "modeRouter",
    "captureCheck",
    "ocr",
    "htr",
    "aiAnalysis",
    "imageFingerprint",
    "pdfaValidate",
    "antivirusScan",
]
ContractStateValue = Literal["draft", "approved", "rejected", "retired"]
FlowStateValue = Literal["draft", "active", "superseded", "rejected"]
DecisionValue = Literal["approved", "rejected", "retired"]


class _Schema(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class _Input(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


# ---- shared parts -------------------------------------------------------------------------------------------------
class ModelRefModel(_Input):
    name: str = Field(min_length=1, max_length=100)
    weights_sha256: str = Field(pattern=SHA256_PATTERN)
    license: str

    @classmethod
    def of(cls, model: ModelRef | None) -> "ModelRefModel | None":
        return (
            None if model is None else cls(name=model.name, weights_sha256=model.weights_sha256, license=model.license)
        )


class DeterminismModel(_Input):
    seed: int = Field(ge=0, le=2_147_483_647)
    device: Literal["cpu", "cuda"]
    deterministic: bool  # `const: true` in the contract; `false` is answered by the service (FLOW-422-001)
    raster_dpi: int | None = Field(default=None, ge=72, le=300)

    @classmethod
    def of(cls, determinism: Determinism | None) -> "DeterminismModel":
        value = determinism or Determinism(seed=0, device="cpu", deterministic=True, raster_dpi=None)
        return cls(seed=value.seed, device=value.device, deterministic=value.deterministic, raster_dpi=value.raster_dpi)  # type: ignore[arg-type]  # the domain only holds the two contract devices


class NodeRefModel(_Input):
    node_id: str = Field(pattern=ID_PATTERN)
    version: str = Field(pattern=SEMVER_PATTERN)

    @classmethod
    def of(cls, ref: NodeRef) -> "NodeRefModel":
        return cls(node_id=ref.node_id, version=ref.version)


NodeRefList = list[NodeRefModel]


class BranchesModel(_Input):
    normalized: NodeRefList = Field(min_length=1, max_length=4)
    old_handwriting: NodeRefList = Field(min_length=1, max_length=4)


class DecisionOut(_Schema):
    decision: DecisionValue
    decided_by: str
    decided_at: datetime
    comment: str | None

    @classmethod
    def of(cls, decision: Decision | None) -> "DecisionOut | None":
        if decision is None:
            return None
        return cls(
            decision=decision.decision.value,
            decided_by=decision.decided_by,
            decided_at=decision.decided_at,
            comment=decision.comment,
        )


# ---- requests -----------------------------------------------------------------------------------------------------
class NodeContractRequest(_Input):
    kind: NodeKindValue
    version: str = Field(pattern=SEMVER_PATTERN)
    params: dict[str, Any]
    model: ModelRefModel | None = None
    determinism: DeterminismModel
    timeout_seconds: int = Field(ge=1)
    comment: str = Field(min_length=1, max_length=500)

    def to_domain(self, node_id: str) -> NewNodeContract:
        return NewNodeContract(
            node_id=node_id,
            kind=NodeKind(self.kind),
            version=self.version,
            params=self.params,
            model=None
            if self.model is None
            else ModelRef(self.model.name, self.model.weights_sha256, self.model.license),
            determinism=Determinism(
                self.determinism.seed,
                self.determinism.device,
                self.determinism.deterministic,
                self.determinism.raster_dpi,
            ),
            timeout_seconds=self.timeout_seconds,
            comment=self.comment,
        )


def _refs(models: NodeRefList) -> tuple[NodeRef, ...]:
    return tuple(NodeRef(model.node_id, model.version) for model in models)


class FlowRequest(_Input):
    version: str = Field(pattern=SEMVER_PATTERN)
    head: NodeRefList = Field(min_length=1, max_length=4)
    branches: BranchesModel
    tail: NodeRefList = Field(min_length=1, max_length=4)
    comment: str = Field(min_length=1, max_length=500)

    def to_domain(self, flow_id: str) -> NewFlow:
        branches = FlowBranches(_refs(self.branches.normalized), _refs(self.branches.old_handwriting))
        return NewFlow(flow_id, self.version, _refs(self.head), branches, _refs(self.tail), self.comment)


class DecisionRequest(_Input):
    decision: DecisionValue
    comment: str = Field(min_length=1, max_length=500)

    def to_domain(self) -> NewDecision:
        return NewDecision(DecisionKind(self.decision), self.comment)


# ---- responses ----------------------------------------------------------------------------------------------------
class NodeContractVersionOut(_Schema):
    node_id: str
    kind: NodeKindValue
    version: str
    state: ContractStateValue
    params: dict[str, Any]
    model: ModelRefModel | None = None
    determinism: DeterminismModel
    timeout_seconds: int
    on_failure: Literal["reject", "fail", "flag"]
    content_sha256: str
    author: str
    comment: str | None
    created_at: datetime
    decision: DecisionOut | None = None
    retirement: DecisionOut | None = None

    @classmethod
    def of(cls, node: NodeContractVersion) -> "NodeContractVersionOut":
        return cls(
            node_id=node.node_id,
            kind=node.kind.value,
            version=node.version,
            state=node.state.value,
            params=dict(node.params),
            model=ModelRefModel.of(node.model),
            determinism=DeterminismModel.of(node.determinism),
            timeout_seconds=node.timeout_seconds,
            on_failure=node.on_failure.value,
            content_sha256=node.content_sha256,
            author=node.author,
            comment=node.comment,
            created_at=node.created_at,
            decision=DecisionOut.of(node.decision),
            retirement=DecisionOut.of(node.retirement),
        )


class FlowVersionOut(_Schema):
    flow_id: str
    version: str
    state: FlowStateValue
    head: list[NodeRefModel]
    branches: BranchesModel
    tail: list[NodeRefModel]
    content_sha256: str
    author: str
    comment: str | None
    created_at: datetime
    decision: DecisionOut | None = None

    @classmethod
    def of(cls, flow: FlowVersion) -> "FlowVersionOut":
        return cls(
            flow_id=flow.flow_id,
            version=flow.version,
            state=flow.state.value,
            head=[NodeRefModel.of(ref) for ref in flow.head],
            branches=BranchesModel(
                normalized=[NodeRefModel.of(ref) for ref in flow.branches.normalized],
                old_handwriting=[NodeRefModel.of(ref) for ref in flow.branches.old_handwriting],
            ),
            tail=[NodeRefModel.of(ref) for ref in flow.tail],
            content_sha256=flow.content_sha256,
            author=flow.author,
            comment=flow.comment,
            created_at=flow.created_at,
            decision=DecisionOut.of(flow.decision),
        )


class RunStepOut(_Schema):
    node_id: str
    kind: NodeKindValue
    section: Literal["head", "branch", "tail"]
    node_version: str
    node_content_sha256: str
    outcome: Literal["passed", "flagged", "rejected", "failed", "skipped"]
    input_sha256: str | None = None
    output_sha256: str | None = None
    result_sha256: str | None = None
    started_at: datetime | None = None
    ended_at: datetime | None = None

    @classmethod
    def of(cls, step: RunStep) -> "RunStepOut":
        return cls(
            node_id=step.node_id,
            kind=step.kind.value,
            section=step.section.value,
            node_version=step.node_version,
            node_content_sha256=step.node_content_sha256,
            outcome=step.outcome.value,
            input_sha256=step.input_sha256,
            output_sha256=step.output_sha256,
            result_sha256=step.result_sha256,
            started_at=step.started_at,
            ended_at=step.ended_at,
        )


class FlowRunOut(_Schema):
    job_id: str
    flow_id: str
    flow_version: str
    flow_content_sha256: str
    requested_mode: Literal["auto", "normalized", "oldHandwriting"]
    mode: Literal["normalized", "oldHandwriting"] | None = None
    mode_decided_by: Literal["caller", "router", "default"] | None = None
    old_handwriting_page_share: float | None = None
    input_sha256: str
    output_sha256: str | None = None
    steps: list[RunStepOut]

    @classmethod
    def of(cls, run: FlowRun) -> "FlowRunOut":
        return cls(
            job_id=run.job_id,
            flow_id=run.flow_id,
            flow_version=run.flow_version,
            flow_content_sha256=run.flow_content_sha256,
            requested_mode=run.requested_mode.value,
            mode=run.mode.value if run.mode else None,
            mode_decided_by=run.mode_decided_by.value if run.mode_decided_by else None,
            old_handwriting_page_share=run.old_handwriting_page_share,
            input_sha256=run.input_sha256,
            output_sha256=run.output_sha256,
            steps=[RunStepOut.of(step) for step in run.steps],
        )


def _pages(page: Page[Any]) -> int:
    return max(page.pages, 1)  # an empty collection has one (empty) page (_shared/canonico.yaml, Collection)


class NodeContractVersionPage(_Schema):
    items: list[NodeContractVersionOut]
    size: int
    page: int
    pages: int
    total: int

    @classmethod
    def of(cls, page: Page[NodeContractVersion]) -> "NodeContractVersionPage":
        items = [NodeContractVersionOut.of(node) for node in page.items]
        return cls(items=items, size=page.size, page=page.page, pages=_pages(page), total=page.total)


class FlowVersionPage(_Schema):
    items: list[FlowVersionOut]
    size: int
    page: int
    pages: int
    total: int

    @classmethod
    def of(cls, page: Page[FlowVersion]) -> "FlowVersionPage":
        items = [FlowVersionOut.of(flow) for flow in page.items]
        return cls(items=items, size=page.size, page=page.page, pages=_pages(page), total=page.total)


def body(schema: BaseModel) -> dict[str, Any]:
    return schema.model_dump(mode="json", by_alias=True)
