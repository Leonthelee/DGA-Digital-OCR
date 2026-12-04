from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Header, Path, Query, Request
from fastapi.responses import JSONResponse

from src.adapters.flows.http.route import JsonBodyRoute
from src.adapters.flows.http.schemas import (
    ID_PATTERN,
    SEMVER_PATTERN,
    ContractStateValue,
    DecisionRequest,
    FlowRequest,
    FlowRunOut,
    FlowStateValue,
    FlowVersionOut,
    FlowVersionPage,
    NodeContractRequest,
    NodeContractVersionOut,
    NodeContractVersionPage,
    NodeKindValue,
    body,
)
from src.container import (
    get_create_flow_version,
    get_create_node_contract_version,
    get_decide_flow_version,
    get_decide_node_contract_version,
    get_get_flow_run,
    get_get_flow_version,
    get_get_node_contract_version,
    get_list_flow_versions,
    get_list_node_contract_versions,
)
from src.domains.flows.models import ContractState, FlowFilter, FlowState, NodeFilter, NodeKind, PageRequest
from src.domains.flows.services.create_flow_version import CreateFlowVersion
from src.domains.flows.services.create_node_contract_version import CreateNodeContractVersion
from src.domains.flows.services.decide_flow import DecideFlowVersion
from src.domains.flows.services.decide_node_contract import DecideNodeContractVersion
from src.domains.flows.services.get_flow_run import GetFlowRun
from src.domains.flows.services.get_flow_version import GetFlowVersion
from src.domains.flows.services.get_node_contract_version import GetNodeContractVersion
from src.domains.flows.services.list_flow_versions import ListFlowVersions
from src.domains.flows.services.list_node_contract_versions import ListNodeContractVersions
from src.infrastructure.http.schemas import PROBLEM_RESPONSE
from src.infrastructure.http.security import identity

MAX_PAGE_SIZE = 200  # a larger `size` is clipped, not refused (_shared/canonico.yaml, Size)

router = APIRouter(route_class=JsonBodyRoute)

NodeIdPath = Annotated[str, Path(alias="nodeId", pattern=ID_PATTERN)]
FlowIdPath = Annotated[str, Path(alias="flowId", pattern=ID_PATTERN)]
VersionPath = Annotated[str, Path(pattern=SEMVER_PATTERN)]
IdempotencyKey = Annotated[UUID, Header(alias="Idempotency-Key")]
PageNumber = Annotated[int, Query(ge=1)]
Size = Annotated[int, Query(ge=1)]


def _problems(*statuses: int) -> dict[int | str, dict[str, object]]:
    # The 403 only documents what the BFF answers: this service never emits it.
    return dict.fromkeys(statuses, PROBLEM_RESPONSE)


def _page(page: int, size: int) -> PageRequest:
    return PageRequest(page=page, size=min(size, MAX_PAGE_SIZE))


def _created(request: Request, path: str, content: dict[str, object]) -> JSONResponse:
    location = f"{request.scope.get('root_path', '')}{path}"
    return JSONResponse(content, status_code=201, headers={"Location": location})


# ---- nodes --------------------------------------------------------------------------------------------------------
@router.get(
    "/nodes",
    operation_id="listNodeContractVersions",
    summary="List node contract versions",
    description="Sorted by node, then version descending. Scope `flows.contracts:read`.",
    tags=["nodes"],
    response_model=NodeContractVersionPage,
    responses=_problems(401, 403, 422, 500, 503),
)
async def list_node_contract_versions(  # noqa: PLR0913  # one parameter per query of the contract
    _subject: Annotated[str, identity("flows.contracts:read")],
    service: Annotated[ListNodeContractVersions, Depends(get_list_node_contract_versions)],
    page: PageNumber = 1,
    size: Size = MAX_PAGE_SIZE,
    node: Annotated[str | None, Query(pattern=ID_PATTERN)] = None,
    kind: NodeKindValue | None = None,
    state: ContractStateValue | None = None,
) -> JSONResponse:
    found = await service.execute(
        NodeFilter(node, NodeKind(kind) if kind else None, ContractState(state) if state else None), _page(page, size)
    )
    return JSONResponse(body(NodeContractVersionPage.of(found)))


@router.post(
    "/nodes/{nodeId}/versions",
    operation_id="createNodeContractVersion",
    summary="Propose a new version of a node contract",
    description="Creates the version in `draft`; `onFailure` comes from the kind. Scope `flows.contracts:write`.",
    tags=["nodes"],
    status_code=201,
    response_model=NodeContractVersionOut,
    responses=_problems(400, 401, 403, 409, 415, 422, 500, 503),
)
async def create_node_contract_version(  # noqa: PLR0913  # the identity, the service, the path, the key, the body
    request: Request,
    subject: Annotated[str, identity("flows.contracts:write")],
    service: Annotated[CreateNodeContractVersion, Depends(get_create_node_contract_version)],
    node_id: NodeIdPath,
    idempotency_key: IdempotencyKey,
    payload: Annotated[NodeContractRequest, Body()],
) -> JSONResponse:
    node = await service.execute(subject, str(idempotency_key), payload.to_domain(node_id))
    path = f"/nodes/{node.node_id}/versions/{node.version}"
    return _created(request, path, body(NodeContractVersionOut.of(node)))


@router.get(
    "/nodes/{nodeId}/versions/{version}",
    operation_id="getNodeContractVersion",
    summary="Read a node contract version",
    description="Scope `flows.contracts:read`.",
    tags=["nodes"],
    response_model=NodeContractVersionOut,
    responses=_problems(401, 403, 404, 500, 503),
)
async def get_node_contract_version(
    _subject: Annotated[str, identity("flows.contracts:read")],
    service: Annotated[GetNodeContractVersion, Depends(get_get_node_contract_version)],
    node_id: NodeIdPath,
    version: VersionPath,
) -> JSONResponse:
    return JSONResponse(body(NodeContractVersionOut.of(await service.execute(node_id, version))))


@router.post(
    "/nodes/{nodeId}/versions/{version}/decisions",
    operation_id="createNodeContractDecision",
    summary="Approve, reject or retire a node contract version",
    description="Four eyes: the decider is not the author. Scope `flows.contracts:approve`.",
    tags=["nodes"],
    status_code=201,
    response_model=NodeContractVersionOut,
    responses=_problems(400, 401, 403, 404, 409, 415, 422, 500, 503),
)
async def create_node_contract_decision(  # noqa: PLR0913  # the identity, the service, the paths, the key, the body
    request: Request,
    subject: Annotated[str, identity("flows.contracts:approve")],
    service: Annotated[DecideNodeContractVersion, Depends(get_decide_node_contract_version)],
    node_id: NodeIdPath,
    version: VersionPath,
    idempotency_key: IdempotencyKey,
    payload: Annotated[DecisionRequest, Body()],
) -> JSONResponse:
    node = await service.execute(subject, str(idempotency_key), node_id, version, payload.to_domain())
    path = f"/nodes/{node.node_id}/versions/{node.version}"
    return _created(request, path, body(NodeContractVersionOut.of(node)))


# ---- flows --------------------------------------------------------------------------------------------------------
@router.get(
    "/flows",
    operation_id="listFlowVersions",
    summary="List flow versions",
    description="Sorted by flow, then version descending. Scope `flows.contracts:read`.",
    tags=["flows"],
    response_model=FlowVersionPage,
    responses=_problems(401, 403, 422, 500, 503),
)
async def list_flow_versions(
    _subject: Annotated[str, identity("flows.contracts:read")],
    service: Annotated[ListFlowVersions, Depends(get_list_flow_versions)],
    page: PageNumber = 1,
    size: Size = MAX_PAGE_SIZE,
    flow: Annotated[str | None, Query(pattern=ID_PATTERN)] = None,
    state: FlowStateValue | None = None,
) -> JSONResponse:
    found = await service.execute(FlowFilter(flow, FlowState(state) if state else None), _page(page, size))
    return JSONResponse(body(FlowVersionPage.of(found)))


@router.post(
    "/flows/{flowId}/versions",
    operation_id="createFlowVersion",
    summary="Propose a new version of a flow",
    description="Creates the version in `draft` after the composition rules. Scope `flows.contracts:write`.",
    tags=["flows"],
    status_code=201,
    response_model=FlowVersionOut,
    responses=_problems(400, 401, 403, 409, 415, 422, 500, 503),
)
async def create_flow_version(  # noqa: PLR0913  # the identity, the service, the path, the key, the body
    request: Request,
    subject: Annotated[str, identity("flows.contracts:write")],
    service: Annotated[CreateFlowVersion, Depends(get_create_flow_version)],
    flow_id: FlowIdPath,
    idempotency_key: IdempotencyKey,
    payload: Annotated[FlowRequest, Body()],
) -> JSONResponse:
    flow = await service.execute(subject, str(idempotency_key), payload.to_domain(flow_id))
    return _created(request, f"/flows/{flow.flow_id}/versions/{flow.version}", body(FlowVersionOut.of(flow)))


@router.get(
    "/flows/{flowId}/versions/{version}",
    operation_id="getFlowVersion",
    summary="Read a flow version",
    description="Scope `flows.contracts:read`.",
    tags=["flows"],
    response_model=FlowVersionOut,
    responses=_problems(401, 403, 404, 500, 503),
)
async def get_flow_version(
    _subject: Annotated[str, identity("flows.contracts:read")],
    service: Annotated[GetFlowVersion, Depends(get_get_flow_version)],
    flow_id: FlowIdPath,
    version: VersionPath,
) -> JSONResponse:
    return JSONResponse(body(FlowVersionOut.of(await service.execute(flow_id, version))))


@router.post(
    "/flows/{flowId}/versions/{version}/decisions",
    operation_id="createFlowDecision",
    summary="Approve or reject a draft flow version",
    description="Approving activates it and supersedes the active one. Scope `flows.contracts:approve`.",
    tags=["flows"],
    status_code=201,
    response_model=FlowVersionOut,
    responses=_problems(400, 401, 403, 404, 409, 415, 422, 500, 503),
)
async def create_flow_decision(  # noqa: PLR0913  # the identity, the service, the paths, the key, the body
    request: Request,
    subject: Annotated[str, identity("flows.contracts:approve")],
    service: Annotated[DecideFlowVersion, Depends(get_decide_flow_version)],
    flow_id: FlowIdPath,
    version: VersionPath,
    idempotency_key: IdempotencyKey,
    payload: Annotated[DecisionRequest, Body()],
) -> JSONResponse:
    flow = await service.execute(subject, str(idempotency_key), flow_id, version, payload.to_domain())
    return _created(request, f"/flows/{flow.flow_id}/versions/{flow.version}", body(FlowVersionOut.of(flow)))


# ---- runs ---------------------------------------------------------------------------------------------------------
@router.get(
    "/runs/{jobId}",
    operation_id="getFlowRun",
    summary="Read the run manifest of an OCR job",
    description="Only the owner of the OCR job sees it; anyone else gets 404. Scope `flows.runs:read`.",
    tags=["runs"],
    response_model=FlowRunOut,
    responses=_problems(401, 403, 404, 500, 503),
)
async def get_flow_run(
    subject: Annotated[str, identity("flows.runs:read")],
    service: Annotated[GetFlowRun, Depends(get_get_flow_run)],
    job_id: Annotated[str, Path(alias="jobId")],  # a plain string: a non-UUID answers 404 (REQ-FLOW-015)
) -> JSONResponse:
    run = await service.execute(subject, job_id)
    return JSONResponse(body(FlowRunOut.of(run)), headers={"Cache-Control": "no-store"})
