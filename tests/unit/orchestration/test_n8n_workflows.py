"""Contract guards for exported n8n workflows under orchestration/n8n/ (REQ-FLOW-023)."""

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.factories.n8n import CREDENTIAL_NAME, CREDENTIAL_TYPE, URL_PREFIX, http_node

ROOT = Path(__file__).resolve().parents[3]
N8N_DIR = ROOT / "orchestration" / "n8n"
DESIGN_DIR = ROOT / "specs" / "design"
CONTRACT_DOMAINS = ("ocr", "flows", "vision", "extraction")
HTTP_NODE = "n8n-nodes-base.httprequest"
# An allowlist, not a denylist: a Code, Function, SSH or database node could reach the service's data
# without going through a public operation, and a new risky node type must fail until someone reviews it.
ALLOWED_NODE_TYPES = frozenset(
    {
        "n8n-nodes-base.manualtrigger",
        "n8n-nodes-base.scheduletrigger",
        "n8n-nodes-base.set",
        "n8n-nodes-base.if",
        "n8n-nodes-base.switch",
        "n8n-nodes-base.wait",
        "n8n-nodes-base.merge",
        "n8n-nodes-base.noop",
        "n8n-nodes-base.stickynote",
        HTTP_NODE,
    }
)
# Both ways n8n sends the bearer credential; any other mode would send the request unauthenticated.
BEARER_MODES = {"predefinedCredentialType": "nodeCredentialType", "genericCredentialType": "genericAuthType"}
HTTP_METHODS = frozenset({"get", "post", "put", "patch", "delete"})
EXPRESSION_RE = re.compile(r"\{\{.*?\}\}")
WHOLE_SEGMENT_EXPRESSION_RE = re.compile(r"^\{\{[^/]*?\}\}$")
TEMPLATE_RE = re.compile(r"\{[^/{}]+\}")
JWT_RE = re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")


@dataclass(frozen=True, slots=True)
class Operation:
    method: str
    pattern: re.Pattern[str]
    required_headers: frozenset[str]


def _load(path: Path, documents: dict[Path, Any]) -> Any:
    """Parse a YAML file once per contract read; `documents` is local to one `_contract_operations` call."""
    resolved = path.resolve()
    if resolved not in documents:
        documents[resolved] = yaml.safe_load(resolved.read_text(encoding="utf-8"))
    return documents[resolved]


def _resolve(ref_or_value: dict[str, Any], contract_file: Path, documents: dict[Path, Any]) -> dict[str, Any]:
    ref = ref_or_value.get("$ref")
    if not isinstance(ref, str):
        return ref_or_value
    file_part, _, pointer = ref.partition("#")
    # A local "#/components/..." reference points into the contract itself.
    document = _load(contract_file.parent / file_part if file_part else contract_file, documents)
    for key in pointer.strip("/").split("/"):
        document = document[key]
    return dict(document)


def _required_headers(
    parameters: list[dict[str, Any]], contract_file: Path, documents: dict[Path, Any]
) -> frozenset[str]:
    resolved = (_resolve(p, contract_file, documents) for p in parameters)
    return frozenset(p["name"].lower() for p in resolved if p.get("in") == "header" and p.get("required"))


def _contract_operations() -> list[Operation]:
    """Every operation of the four public contracts, read from their openapi.yaml."""
    operations: list[Operation] = []
    documents: dict[Path, Any] = {}
    for domain in CONTRACT_DOMAINS:
        contract_file = DESIGN_DIR / domain / "openapi.yaml"
        contract = _load(contract_file, documents)
        base = contract["servers"][0]["url"].rstrip("/")
        for path, item in contract["paths"].items():
            literal_parts = TEMPLATE_RE.split(base + path)
            pattern = re.compile("^" + "[^/]+".join(re.escape(part) for part in literal_parts) + "$")
            for method, operation in item.items():
                if method in HTTP_METHODS:
                    headers = _required_headers(operation.get("parameters", []), contract_file, documents)
                    operations.append(Operation(method.upper(), pattern, headers))
    return operations


def _iter_strings_and_keys(value: Any, path: str = "") -> Iterator[tuple[str, str]]:
    if isinstance(value, dict):
        for key, item in value.items():
            key_path = f"{path}.{key}" if path else str(key)
            if key == "pinData":
                yield key_path, "__PIN_DATA_KEY__"
            yield from _iter_strings_and_keys(item, key_path)
    elif isinstance(value, list):
        for idx, item in enumerate(value):
            yield from _iter_strings_and_keys(item, f"{path}[{idx}]")
    elif isinstance(value, str):
        yield path, value


def _check_credential(name: str, node: dict[str, Any], params: dict[str, Any]) -> list[str]:
    credentials = node.get("credentials") or {}
    credential = credentials.get(CREDENTIAL_TYPE) if isinstance(credentials, dict) else None
    mode_field = BEARER_MODES.get(str(params.get("authentication")))
    if not isinstance(credential, dict) or credential.get("name") != CREDENTIAL_NAME:
        return [f"node {name!r} must authenticate with the {CREDENTIAL_TYPE} credential {CREDENTIAL_NAME!r}"]
    if mode_field is None or params.get(mode_field) != CREDENTIAL_TYPE:
        return [f"node {name!r} keeps {CREDENTIAL_NAME!r} but does not send it as {CREDENTIAL_TYPE}"]
    return []


def _api_path(name: str, raw_url: str) -> tuple[str | None, list[str]]:
    """The URL path with each n8n expression replaced by one segment, or a problem."""
    path = raw_url.strip().removeprefix(URL_PREFIX).split("?", 1)[0]
    segments = path.split("/")
    for segment in segments:
        if EXPRESSION_RE.search(segment) and not WHOLE_SEGMENT_EXPRESSION_RE.match(segment):
            # A partial segment ("jobs{{ x }}") can turn into any path once n8n evaluates it.
            return None, [f"node {name!r} url {raw_url!r} mixes an expression with text in one path segment"]
    return "/".join("x" if EXPRESSION_RE.search(s) else s for s in segments), []


def _sent_headers(params: dict[str, Any]) -> set[str]:
    header_block = params.get("headerParameters") or {}
    entries = header_block.get("parameters", []) if params.get("sendHeaders") else []
    return {str(entry.get("name", "")).lower() for entry in entries if str(entry.get("value", "")).strip()}


def _check_http_node(name: str, node: dict[str, Any], operations: list[Operation]) -> list[str]:
    params = node.get("parameters") if isinstance(node.get("parameters"), dict) else {}
    problems = _check_credential(name, node, params)
    raw_url = params.get("url")
    if not isinstance(raw_url, str) or not raw_url.strip().startswith(URL_PREFIX):
        return [*problems, f"node {name!r} url {raw_url!r} must start with {URL_PREFIX!r}"]
    api_path, path_problems = _api_path(name, raw_url)
    if api_path is None:
        return problems + path_problems
    method = str(params.get("method", "GET")).upper()
    matches = [op for op in operations if op.method == method and op.pattern.match(api_path)]
    if not matches:
        return [*problems, f"node {name!r} calls {method} {api_path!r}, which is not an operation of the contracts"]
    missing = matches[0].required_headers - _sent_headers(params)
    problems.extend(f"node {name!r} does not send the required header {header!r}" for header in sorted(missing))
    return problems


def _check_node(node: Any, operations: list[Operation]) -> list[str]:
    if not isinstance(node, dict):
        return ["node entry must be an object"]
    name = str(node.get("name", "<unnamed>"))
    node_type = str(node.get("type", "")).lower()
    if node_type not in ALLOWED_NODE_TYPES:
        return [f"node {name!r} uses forbidden type {node.get('type')!r}"]
    if node_type == HTTP_NODE:
        return _check_http_node(name, node, operations)
    return []


def _check_secrets_and_pindata(workflow: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    for loc, val in _iter_strings_and_keys(workflow):
        if val == "__PIN_DATA_KEY__":
            problems.append(f"forbidden pinData key at {loc}")
        elif val.startswith("Bearer "):
            problems.append(f"literal Bearer token at {loc}")
        elif JWT_RE.search(val):
            problems.append(f"literal JWT value at {loc}")
    return problems


def check_workflow(workflow: dict[str, Any]) -> list[str]:
    """Validate that an exported n8n workflow calls only contract operations and holds no secrets or pinData."""
    problems: list[str] = []
    nodes = workflow.get("nodes")
    connections = workflow.get("connections")
    if not isinstance(nodes, list):
        problems.append("workflow must define a 'nodes' list")
    else:
        operations = _contract_operations()
        for node in nodes:
            problems.extend(_check_node(node, operations))
    if not isinstance(connections, dict):
        problems.append("workflow must define a 'connections' object")
    problems.extend(_check_secrets_and_pindata(workflow))
    return problems


def _single(node: dict[str, Any]) -> dict[str, Any]:
    return {"nodes": [node], "connections": {}}


IDEMPOTENCY = {"Idempotency-Key": "={{ $json.idempotencyKey }}"}


@pytest.mark.req("REQ-FLOW-023")
def test_n8n_workflows_only_call_public_apis_without_secrets() -> None:
    files = sorted(N8N_DIR.glob("*.json"))
    assert files, f"Expected at least one exported n8n workflow under {N8N_DIR}"
    for path in files:
        workflow = json.loads(path.read_text(encoding="utf-8"))
        problems = check_workflow(workflow)
        assert not problems, f"{path.name} failed n8n workflow checks:\n" + "\n".join(problems)


@pytest.mark.req("REQ-FLOW-023")
def test_n8n_workflow_checker_rejects_foreign_urls_db_nodes_and_secrets() -> None:
    foreign = http_node("Bad HTTP", "")
    foreign["parameters"]["url"] = "http://db:5432/x"
    bad_workflow = {
        "pinData": {"Manual Trigger": []},
        "nodes": [
            foreign,
            {"name": "Direct Postgres", "type": "n8n-nodes-base.postgres", "parameters": {"query": "SELECT 1"}},
            {
                "name": "Leaked Token",
                "type": "n8n-nodes-base.set",
                "parameters": {"token": "Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ4In0.sig"},
            },
        ],
        "connections": {},
    }
    problems = check_workflow(bad_workflow)
    assert any("http://db:5432/x" in p for p in problems)
    assert any("postgres" in p.lower() for p in problems)
    assert any("pinData" in p for p in problems)
    assert any("Bearer" in p for p in problems)


@pytest.mark.req("REQ-FLOW-023")
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/ocr/v1/admin/jobs"),  # under a public prefix, but not in the contract
        ("GET", "/ocr/v1/jobs/{{ $json.jobId }}/internals"),
        ("DELETE", "/ocr/v1/jobs/{{ $json.jobId }}"),  # existing path, method not in the contract
        ("GET", "/billing/v1/invoices"),
    ],
)
def test_n8n_workflow_checker_rejects_paths_and_methods_outside_the_contracts(method: str, path: str) -> None:
    problems = check_workflow(_single(http_node("Off contract", path, method)))
    assert any("not an operation of the contracts" in p for p in problems)


@pytest.mark.req("REQ-FLOW-023")
@pytest.mark.parametrize(
    ("method", "path", "headers"),
    [
        ("POST", "/ocr/v1/jobs", IDEMPOTENCY),
        ("GET", "/ocr/v1/jobs/{{ $('GET Poll OCR Job').item.json.jobId }}/results", None),
        ("GET", "/flows/v1/runs/{{ $json.jobId }}?view=summary", None),  # the query string is not the path
        ("POST", "/extraction/v1/jobs/{{ $json.jobId }}/validations", IDEMPOTENCY),
    ],
)
def test_n8n_workflow_checker_accepts_contract_operations(
    method: str, path: str, headers: dict[str, str] | None
) -> None:
    assert check_workflow(_single(http_node("In contract", path, method, headers=headers))) == []


@pytest.mark.req("REQ-FLOW-023")
@pytest.mark.parametrize("path", ["/ocr/v1/jobs/{{ $json.jobId }}x", "/ocr/v1/jobs{{ $json.rest }}"])
def test_n8n_workflow_checker_rejects_expressions_that_are_not_a_whole_segment(path: str) -> None:
    problems = check_workflow(_single(http_node("Partial segment", path)))
    assert any("mixes an expression" in p for p in problems)


@pytest.mark.req("REQ-FLOW-023")
def test_n8n_workflow_checker_requires_the_contract_idempotency_header() -> None:
    problems = check_workflow(_single(http_node("No key", "/ocr/v1/jobs", "POST")))
    assert any("idempotency-key" in p for p in problems)


@pytest.mark.req("REQ-FLOW-023")
@pytest.mark.parametrize("node_type", ["n8n-nodes-base.code", "n8n-nodes-base.function", "n8n-nodes-base.ssh"])
def test_n8n_workflow_checker_rejects_code_and_shell_nodes(node_type: str) -> None:
    problems = check_workflow(_single({"name": "Escape hatch", "type": node_type, "parameters": {}}))
    assert any("forbidden type" in p for p in problems)


@pytest.mark.req("REQ-FLOW-023")
@pytest.mark.parametrize("credential", [None, "personal-token"])
def test_n8n_workflow_checker_requires_the_dga_api_credential(credential: str | None) -> None:
    problems = check_workflow(
        _single(http_node("No service account", "/ocr/v1/jobs/{{ $json.jobId }}", credential=credential))
    )
    assert any(CREDENTIAL_NAME in p for p in problems)


@pytest.mark.req("REQ-FLOW-023")
@pytest.mark.parametrize("authentication", ["none", "genericCredentialType"])
def test_n8n_workflow_checker_requires_the_credential_to_be_sent(authentication: str) -> None:
    # "none" drops auth; generic mode without genericAuthType=httpBearerAuth sends some other credential.
    node = http_node("Auth off", "/ocr/v1/jobs/{{ $json.jobId }}", authentication=authentication)
    assert any("does not send it" in p for p in check_workflow(_single(node)))
