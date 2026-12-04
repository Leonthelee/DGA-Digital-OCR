"""Contract guards for exported n8n workflows under orchestration/n8n/ (REQ-FLOW-023)."""

import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

N8N_DIR = Path(__file__).resolve().parents[3] / "orchestration" / "n8n"
URL_PREFIX = "={{ $env.DGA_API_BASE_URL }}"
ALLOWED_API_PREFIXES = ("/ocr/v1/", "/flows/v1/", "/vision/v1/", "/extraction/v1/")
FORBIDDEN_NODE_TOKENS = ("postgres", "mongodb", "mysql", "microsoftsql", "redis", "executecommand")
JWT_RE = re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")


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


def _check_node(node: Any) -> list[str]:
    if not isinstance(node, dict):
        return ["node entry must be an object"]
    problems: list[str] = []
    name = str(node.get("name", "<unnamed>"))
    node_type = str(node.get("type", "")).lower()
    for token in FORBIDDEN_NODE_TOKENS:
        if token in node_type:
            problems.append(f"node {name!r} uses forbidden type {node.get('type')!r}")
    params = node.get("parameters")
    if isinstance(params, dict) and isinstance(params.get("url"), str):
        raw_url = params["url"].strip()
        if not raw_url.startswith(URL_PREFIX):
            problems.append(f"node {name!r} url {raw_url!r} must start with {URL_PREFIX!r}")
        else:
            api_path = raw_url.removeprefix(URL_PREFIX)
            if not api_path.startswith(ALLOWED_API_PREFIXES):
                problems.append(f"node {name!r} calls non-contract path {api_path!r}")
    return problems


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
    """Validate that an exported n8n workflow calls only public APIs and holds no secrets or pinData."""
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
            {
                "name": "Bad HTTP",
                "type": "n8n-nodes-base.httpRequest",
                "parameters": {"url": "http://db:5432/x"},
            },
            {
                "name": "Direct Postgres",
                "type": "n8n-nodes-base.postgres",
                "parameters": {"query": "SELECT 1"},
            },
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
