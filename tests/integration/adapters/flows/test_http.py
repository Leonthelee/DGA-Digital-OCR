"""The flows HTTP adapter with its services fed by in-memory ports: statuses, bodies, headers and Problem codes."""

import asyncio
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from src import container
from src.core.errors import FieldIssue, ProblemError
from src.domains.flows import errors
from src.domains.flows.models import FlowState, NodeKind, PinnedFlow, RequestedMode
from src.domains.flows.services.create_flow_version import CreateFlowVersion
from src.domains.flows.services.create_node_contract_version import CreateNodeContractVersion
from src.domains.flows.services.decide_flow import DecideFlowVersion
from src.domains.flows.services.decide_node_contract import DecideNodeContractVersion
from src.domains.flows.services.get_flow_run import GetFlowRun
from src.domains.flows.services.get_flow_version import GetFlowVersion
from src.domains.flows.services.get_node_contract_version import GetNodeContractVersion
from src.domains.flows.services.list_flow_versions import ListFlowVersions
from src.domains.flows.services.list_node_contract_versions import ListNodeContractVersions
from src.domains.flows.services.start_flow_run import StartFlowRun
from src.main import create_app
from tests.unit.domains.flows.defaults import DEFAULT_PARAMS
from tests.unit.domains.flows.fakes import (
    FakeModelStore,
    FakeRegistry,
    FakeRunRepository,
    clock,
    registry_with_bootstrap_nodes,
    stored_flow,
)

pytestmark = pytest.mark.integration

KEY = "0b8f8a0e-6a1c-4b8e-9d5d-3f0f2b7c9a11"
JOB = "6b1f0e2a-3c4d-4e5f-8a9b-0c1d2e3f4a5b"
READ, WRITE, APPROVE, RUNS = (
    "flows.contracts:read",
    "flows.contracts:write",
    "flows.contracts:approve",
    "flows.runs:read",
)
NODE_BODY: dict[str, Any] = {
    "kind": "captureCheck",
    "version": "1.1.0",
    "params": DEFAULT_PARAMS[NodeKind.CAPTURE_CHECK],
    "determinism": {"seed": 0, "device": "cpu", "deterministic": True},
    "timeoutSeconds": 600,
    "comment": "Stricter capture.",
}
FLOW_BODY: dict[str, Any] = {
    "version": "1.1.0",
    "head": [{"nodeId": "pdfInspect", "version": "1.0.0"}, {"nodeId": "modeRouter", "version": "1.0.0"}],
    "branches": {
        "normalized": [{"nodeId": "captureCheck", "version": "1.0.0"}, {"nodeId": "ocr", "version": "1.0.0"}],
        "oldHandwriting": [{"nodeId": "captureCheck", "version": "1.0.0"}, {"nodeId": "ocr", "version": "1.0.0"}],
    },
    "tail": [
        {"nodeId": "imageFingerprint", "version": "1.0.0"},
        {"nodeId": "pdfaValidate", "version": "1.0.0"},
        {"nodeId": "antivirusScan", "version": "1.0.0"},
    ],
    "comment": "Second version.",
}


class Ports:
    def __init__(self) -> None:
        self.registry: FakeRegistry = registry_with_bootstrap_nodes()
        self.registry.flows[("ocrStandard", "1.0.0")] = stored_flow("1.0.0", FlowState.ACTIVE, author="migration")
        self.runs = FakeRunRepository()
        self.models = FakeModelStore()


@pytest.fixture
def ports() -> Ports:
    return Ports()


def _override(client_app: Any, ports: Ports) -> None:
    registry = ports.registry
    overrides: dict[Callable[[], object], Callable[[], object]] = {
        container.get_create_node_contract_version: lambda: CreateNodeContractVersion(registry, 1800, clock),
        container.get_get_node_contract_version: lambda: GetNodeContractVersion(registry),
        container.get_list_node_contract_versions: lambda: ListNodeContractVersions(registry),
        container.get_decide_node_contract_version: lambda: DecideNodeContractVersion(registry, ports.models, clock),
        container.get_create_flow_version: lambda: CreateFlowVersion(registry, clock),
        container.get_get_flow_version: lambda: GetFlowVersion(registry),
        container.get_list_flow_versions: lambda: ListFlowVersions(registry),
        container.get_decide_flow_version: lambda: DecideFlowVersion(registry, clock),
        container.get_get_flow_run: lambda: GetFlowRun(ports.runs),
    }
    client_app.dependency_overrides.update(overrides)


@pytest.fixture
def client(ports: Ports, fresh_container: None) -> Iterator[TestClient]:
    app = create_app()
    _override(app.state.domain_apps["flows"], ports)
    yield TestClient(app, raise_server_exceptions=False)


def _post(client: TestClient, path: str, headers: dict[str, str], payload: Any, key: str | None = KEY) -> Response:
    extra = {"Idempotency-Key": key} if key else {}
    return client.post(f"/flows/v1{path}", json=payload, headers={**headers, **extra})


def assert_problem(response: Response, status: int, code: str) -> dict[str, Any]:
    assert response.status_code == status, response.text
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.headers.get("cache-control") == "no-store"
    problem: dict[str, Any] = response.json()
    assert (problem["status"], problem["code"]) == (status, code)
    assert {"type", "title", "trace"} <= set(problem)
    return problem


# ---- success paths ------------------------------------------------------------------------------------------------
@pytest.mark.req("REQ-FLOW-001")
def test_create_a_node_version(client: TestClient, auth: Callable[..., dict[str, str]]) -> None:
    response = _post(client, "/nodes/captureCheck/versions", auth(WRITE), NODE_BODY)

    assert response.status_code == 201
    assert response.headers["Location"] == "/flows/v1/nodes/captureCheck/versions/1.1.0"
    body = response.json()
    assert (body["nodeId"], body["state"], body["onFailure"], body["author"]) == (
        "captureCheck",
        "draft",
        "reject",
        "user-1",
    )
    assert (body["model"], body["decision"], body["retirement"]) == (None, None, None)
    assert len(body["contentSha256"]) == 64


@pytest.mark.req("REQ-FLOW-005")
def test_read_and_list_node_versions(client: TestClient, auth: Callable[..., dict[str, str]]) -> None:
    one = client.get("/flows/v1/nodes/ocr/versions/1.0.0", headers=auth(READ))
    assert (one.status_code, one.json()["kind"]) == (200, "ocr")

    page = client.get("/flows/v1/nodes", params={"node": "ocr", "kind": "ocr", "size": 500}, headers=auth(READ))
    assert page.status_code == 200
    body = page.json()
    assert (body["size"], body["page"], body["pages"], body["total"]) == (200, 1, 1, 1)
    assert [item["nodeId"] for item in body["items"]] == ["ocr"]
    empty = client.get("/flows/v1/nodes", params={"state": "draft"}, headers=auth(READ)).json()
    assert (empty["items"], empty["pages"], empty["total"]) == ([], 1, 0)


@pytest.mark.req("REQ-FLOW-006", "REQ-FLOW-008")
def test_create_decide_read_and_list_flows(
    client: TestClient, make_token: Callable[..., str], auth: Callable[..., dict[str, str]]
) -> None:
    created = _post(client, "/flows/ocrStandard/versions", auth(WRITE), FLOW_BODY)
    assert created.status_code == 201
    assert created.headers["Location"] == "/flows/v1/flows/ocrStandard/versions/1.1.0"
    assert created.json()["branches"]["oldHandwriting"][1] == {"nodeId": "ocr", "version": "1.0.0"}

    reviewer = {"Authorization": f"Bearer {make_token(APPROVE, subject='reviewer-2')}"}
    decided = _post(
        client, "/flows/ocrStandard/versions/1.1.0/decisions", reviewer, {"decision": "approved", "comment": "Ok."}
    )
    assert decided.status_code == 201
    assert decided.headers["Location"] == "/flows/v1/flows/ocrStandard/versions/1.1.0"
    assert (decided.json()["state"], decided.json()["decision"]["decidedBy"]) == ("active", "reviewer-2")

    old = client.get("/flows/v1/flows/ocrStandard/versions/1.0.0", headers=auth(READ)).json()
    assert old["state"] == "superseded"
    listed = client.get("/flows/v1/flows", params={"state": "active"}, headers=auth(READ)).json()
    assert [item["version"] for item in listed["items"]] == ["1.1.0"]


@pytest.mark.req("REQ-FLOW-009")
def test_decide_a_node_version(
    client: TestClient, make_token: Callable[..., str], auth: Callable[..., dict[str, str]]
) -> None:
    _post(client, "/nodes/captureCheck/versions", auth(WRITE), NODE_BODY)
    reviewer = {"Authorization": f"Bearer {make_token(APPROVE, subject='reviewer-2')}"}
    response = _post(
        client, "/nodes/captureCheck/versions/1.1.0/decisions", reviewer, {"decision": "approved", "comment": "Ok."}
    )
    assert response.status_code == 201
    assert response.headers["Location"] == "/flows/v1/nodes/captureCheck/versions/1.1.0"
    assert response.json()["decision"]["decision"] == "approved"


@pytest.mark.req("REQ-FLOW-015")
def test_read_ones_own_run(client: TestClient, ports: Ports, auth: Callable[..., dict[str, str]]) -> None:
    pinned = PinnedFlow(stored_flow("1.0.0", FlowState.ACTIVE), {})
    asyncio.run(StartFlowRun(ports.runs, clock).execute(pinned, JOB, "user-1", RequestedMode.AUTO, "i" * 64))

    response = client.get(f"/flows/v1/runs/{JOB}", headers=auth(RUNS))
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert (body["jobId"], body["requestedMode"], body["mode"], body["steps"]) == (JOB, "auto", None, [])
    for job_id in ("1a2b3c4d-0000-4000-8000-000000000000", "not-a-uuid"):
        assert_problem(client.get(f"/flows/v1/runs/{job_id}", headers=auth(RUNS)), 404, "FLOW-404-001")


@pytest.mark.req("REQ-FLOW-004")
def test_a_replay_answers_201_with_the_same_body(client: TestClient, auth: Callable[..., dict[str, str]]) -> None:
    first = _post(client, "/nodes/captureCheck/versions", auth(WRITE), NODE_BODY)
    again = _post(client, "/nodes/captureCheck/versions", auth(WRITE), NODE_BODY)
    assert (first.status_code, again.status_code) == (201, 201)
    assert again.json() == first.json()
    assert_problem(
        _post(client, "/nodes/captureCheck/versions", auth(WRITE), {**NODE_BODY, "comment": "Other."}),
        409,
        "FLOW-409-005",
    )


# ---- 401, 400, 415, 422 -------------------------------------------------------------------------------------------
OPERATIONS = [
    ("get", "/nodes"),
    ("post", "/nodes/captureCheck/versions"),
    ("get", "/nodes/ocr/versions/1.0.0"),
    ("post", "/nodes/ocr/versions/1.0.0/decisions"),
    ("get", "/flows"),
    ("post", "/flows/ocrStandard/versions"),
    ("get", "/flows/ocrStandard/versions/1.0.0"),
    ("post", "/flows/ocrStandard/versions/1.0.0/decisions"),
    ("get", f"/runs/{JOB}"),
]


@pytest.mark.req("REQ-FLOW-016")
@pytest.mark.parametrize(("method", "path"), OPERATIONS)
def test_every_operation_needs_an_identity_before_the_body(
    client: TestClient, make_token: Callable[..., str], method: str, path: str
) -> None:
    for headers in ({}, {"Authorization": "Bearer not-a-token"}):
        response = client.request(
            method, f"/flows/v1{path}", content=b"{not json", headers={**headers, "Content-Type": "application/json"}
        )
        assert_problem(response, 401, "FLOW-401-001")


@pytest.mark.req("REQ-FLOW-002")
def test_bad_json_and_bad_media_type(client: TestClient, auth: Callable[..., dict[str, str]]) -> None:
    headers = {**auth(WRITE), "Idempotency-Key": KEY}
    bad_json = client.post(
        "/flows/v1/nodes/captureCheck/versions",
        content=b"{not json",
        headers={**headers, "Content-Type": "application/json"},
    )
    assert_problem(bad_json, 400, "FLOW-400-001")
    text = client.post(
        "/flows/v1/nodes/captureCheck/versions", content=b"x", headers={**headers, "Content-Type": "text/plain"}
    )
    assert_problem(text, 415, "FLOW-415-001")


@pytest.mark.req("REQ-FLOW-002")
@pytest.mark.parametrize(
    ("change", "key", "pointers"),
    [
        ({"kind": None}, KEY, ["/kind"]),
        ({"version": "1.0"}, KEY, ["/version"]),
        ({"comment": ""}, KEY, ["/comment"]),
        ({}, None, ["/Idempotency-Key"]),
        ({}, "not-a-uuid", ["/Idempotency-Key"]),
        ({"determinism": {"seed": 0, "device": "cpu", "deterministic": False}}, KEY, ["/determinism/deterministic"]),
    ],
)
def test_invalid_fields_are_422_001(
    client: TestClient,
    auth: Callable[..., dict[str, str]],
    change: dict[str, Any],
    key: str | None,
    pointers: list[str],
) -> None:
    payload = {k: v for k, v in {**NODE_BODY, **change}.items() if v is not None}
    problem = assert_problem(
        _post(client, "/nodes/captureCheck/versions", auth(WRITE), payload, key), 422, "FLOW-422-001"
    )
    assert [error["field"] for error in problem["errors"]] == pointers
    assert all(set(error) == {"field", "message"} for error in problem["errors"])  # the value is never echoed


@pytest.mark.req("REQ-FLOW-002")
def test_bad_params_are_422_002(client: TestClient, auth: Callable[..., dict[str, str]]) -> None:
    payload = {**NODE_BODY, "params": {**NODE_BODY["params"], "minDpi": 10}}
    problem = assert_problem(_post(client, "/nodes/captureCheck/versions", auth(WRITE), payload), 422, "FLOW-422-002")
    assert [error["field"] for error in problem["errors"]] == ["/params/minDpi"]


@pytest.mark.req("REQ-FLOW-006")
def test_a_broken_flow_is_422_003_naming_the_rule(client: TestClient, auth: Callable[..., dict[str, str]]) -> None:
    payload = {**FLOW_BODY, "tail": FLOW_BODY["tail"][:2]}
    problem = assert_problem(_post(client, "/flows/ocrStandard/versions", auth(WRITE), payload), 422, "FLOW-422-003")
    assert "rule 5" in problem["detail"]


# ---- error mapping ------------------------------------------------------------------------------------------------
class Raising:
    def __init__(self, error: ProblemError) -> None:
        self.error = error

    async def execute(self, *args: object) -> None:
        raise self.error


@pytest.mark.req("REQ-FLOW-015", "REQ-FLOW-004")
@pytest.mark.parametrize(
    "error",
    [
        errors.RunNotFoundError(),
        errors.VersionNotFoundError(),
        errors.VersionNotNewerError(),
        errors.AuthorCannotDecideError(),
        errors.WrongStateError(),
        errors.FlowReferencesUnapprovedNodeError(),
        errors.IdempotencyConflictError(),
        errors.NodeInUseError(),
        errors.InvalidParamsError([FieldIssue("/params/x", "unknown parameter")]),
        errors.WeightsNotFoundError(),
        errors.RegistryUnavailableError(9),
    ],
    ids=lambda error: error.code,
)
def test_every_service_error_reaches_the_client_as_its_problem(
    ports: Ports, fresh_container: None, auth: Callable[..., dict[str, str]], error: ProblemError
) -> None:
    app = create_app()
    flows_app = app.state.domain_apps["flows"]
    _override(flows_app, ports)
    flows_app.dependency_overrides[container.get_decide_node_contract_version] = lambda: Raising(error)
    client = TestClient(app, raise_server_exceptions=False)

    response = _post(
        client, "/nodes/ocr/versions/1.0.0/decisions", auth(APPROVE), {"decision": "approved", "comment": "x"}
    )

    assert_problem(response, error.status, error.code)
    if error.retry_after_seconds is not None:
        assert response.headers["retry-after"] == "9"


@pytest.mark.req("REQ-FLOW-020")
@pytest.mark.parametrize("method", ["delete", "put", "patch"])
def test_nothing_is_ever_changed_or_deleted_through_the_api(
    client: TestClient, auth: Callable[..., dict[str, str]], method: str
) -> None:
    response = client.request(method, "/flows/v1/nodes/ocr/versions/1.0.0", headers=auth(WRITE))
    assert_problem(response, 405, "FLOW-405-000")
