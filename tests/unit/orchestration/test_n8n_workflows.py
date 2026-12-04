"""Contract guards for exported n8n workflows under orchestration/n8n/ (REQ-FLOW-023)."""

import json
import re
from collections.abc import Iterator
from functools import cache
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
N8N_DIR = ROOT / "orchestration" / "n8n"
DESIGN_DIR = ROOT / "specs" / "design"
CONTRACT_DOMAINS = ("ocr", "flows", "vision", "extraction")
URL_PREFIX = "={{ $env.DGA_API_BASE_URL }}"
CREDENTIAL_TYPE = "httpBearerAuth"
CREDENTIAL_NAME = "dga-api"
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
HTTP_METHODS = frozenset({"get", "post", "put", "patch", "delete"})
EXPRESSION_RE = re.compile(r"\{\{.*?\}\}")
TEMPLATE_RE = re.compile(r"\{[^/{}]+\}")
JWT_RE = re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")


@cache
def _contract_operations() -> tuple[tuple[str, re.Pattern[str]], ...]:
    """(METHOD, full-path regex) of every operation in the four public contracts."""
    operations: list[tuple[str, re.Pattern[str]]] = []
    for domain in CONTRACT_DOMAINS:
        contract = yaml.safe_load((DESIGN_DIR / domain / "openapi.yaml").read_text(encoding="utf-8"))
        base = contract["servers"][0]["url"].rstrip("/")
        for path, item in contract["paths"].items():
            literal_parts = TEMPLATE_RE.split(base + path)
            pattern = re.compile("^" + "[^/]+".join(re.escape(part) for part in literal_parts) + "$")
            operations.extend((method.upper(), pattern) for method in item if method in HTTP_METHODS)
    return tuple(operations)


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


def _check_http_node(name: str, node: dict[str, Any]) -> list[str]:
    params = node.get("parameters") if isinstance(node.get("parameters"), dict) else {}
    problems: list[str] = []
    credentials = node.get("credentials") or {}
    credential = credentials.get(CREDENTIAL_TYPE) if isinstance(credentials, dict) else None
    if not isinstance(credential, dict) or credential.get("name") != CREDENTIAL_NAME:
        problems.append(f"node {name!r} must authenticate with the {CREDENTIAL_TYPE} credential {CREDENTIAL_NAME!r}")
    raw_url = params.get("url")
    if not isinstance(raw_url, str) or not raw_url.strip().startswith(URL_PREFIX):
        problems.append(f"node {name!r} url {raw_url!r} must start with {URL_PREFIX!r}")
        return problems
    # n8n expressions inside the path stand for one path segment (an id taken from a previous node).
    api_path = EXPRESSION_RE.sub("x", raw_url.strip().removeprefix(URL_PREFIX))
    method = str(params.get("method", "GET")).upper()
    if not any(op_method == method and pattern.match(api_path) for op_method, pattern in _contract_operations()):
        problems.append(f"node {name!r} calls {method} {api_path!r}, which is not an operation of the contracts")
    return problems


def _check_node(node: Any) -> list[str]:
    if not isinstance(node, dict):
        return ["node entry must be an object"]
    name = str(node.get("name", "<unnamed>"))
    node_type = str(node.get("type", "")).lower()
    if node_type not in ALLOWED_NODE_TYPES:
        return [f"node {name!r} uses forbidden type {node.get('type')!r}"]
    if node_type == HTTP_NODE:
        return _check_http_node(name, node)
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
        for node in nodes:
            problems.extend(_check_node(node))
    if not isinstance(connections, dict):
        problems.append("workflow must define a 'connections' object")
    problems.extend(_check_secrets_and_pindata(workflow))
    return problems


def _http_node(name: str, url: str, method: str = "GET", credential: str | None = CREDENTIAL_NAME) -> dict[str, Any]:
    params = {"method": method, "url": url}
    node: dict[str, Any] = {"name": name, "type": "n8n-nodes-base.httpRequest", "parameters": params}
    if credential is not None:
        node["credentials"] = {CREDENTIAL_TYPE: {"name": credential}}
    return node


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
    bad_workflow = {
        "pinData": {"Manual Trigger": []},
        "nodes": [
            _http_node("Bad HTTP", "http://db:5432/x"),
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
    workflow = {"nodes": [_http_node("Off contract", URL_PREFIX + path, method)], "connections": {}}
    assert any("not an operation of the contracts" in p for p in check_workflow(workflow))


@pytest.mark.req("REQ-FLOW-023")
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/ocr/v1/jobs"),
        ("GET", "/ocr/v1/jobs/{{ $('GET Poll OCR Job').item.json.jobId }}/results"),
        ("GET", "/flows/v1/runs/{{ $json.jobId }}"),
        ("POST", "/extraction/v1/jobs/{{ $json.jobId }}/validations"),
    ],
)
def test_n8n_workflow_checker_accepts_contract_operations(method: str, path: str) -> None:
    workflow = {"nodes": [_http_node("In contract", URL_PREFIX + path, method)], "connections": {}}
    assert check_workflow(workflow) == []


@pytest.mark.req("REQ-FLOW-023")
@pytest.mark.parametrize("node_type", ["n8n-nodes-base.code", "n8n-nodes-base.function", "n8n-nodes-base.ssh"])
def test_n8n_workflow_checker_rejects_code_and_shell_nodes(node_type: str) -> None:
    workflow = {"nodes": [{"name": "Escape hatch", "type": node_type, "parameters": {}}], "connections": {}}
    assert any("forbidden type" in p for p in check_workflow(workflow))


@pytest.mark.req("REQ-FLOW-023")
@pytest.mark.parametrize("credential", [None, "personal-token"])
def test_n8n_workflow_checker_requires_the_dga_api_credential(credential: str | None) -> None:
    node = _http_node("No service account", URL_PREFIX + "/ocr/v1/jobs", "POST", credential)
    workflow = {"nodes": [node], "connections": {}}
    assert any(CREDENTIAL_NAME in p for p in check_workflow(workflow))
