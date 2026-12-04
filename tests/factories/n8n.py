"""Builders of exported n8n workflow nodes for the orchestration guard tests."""

from typing import Any

URL_PREFIX = "={{ $env.DGA_API_BASE_URL }}"
CREDENTIAL_TYPE = "httpBearerAuth"
CREDENTIAL_NAME = "dga-api"


def http_node(
    name: str,
    path: str,
    method: str = "GET",
    *,
    credential: str | None = CREDENTIAL_NAME,
    authentication: str = "predefinedCredentialType",
    headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    """An HTTP Request node as n8n exports it, calling `path` under the API base URL."""
    params: dict[str, Any] = {
        "method": method,
        "url": URL_PREFIX + path,
        "authentication": authentication,
        "nodeCredentialType": CREDENTIAL_TYPE,
    }
    if headers:
        params["sendHeaders"] = True
        params["headerParameters"] = {"parameters": [{"name": k, "value": v} for k, v in headers.items()]}
    node: dict[str, Any] = {"name": name, "type": "n8n-nodes-base.httpRequest", "parameters": params}
    if credential is not None:
        node["credentials"] = {CREDENTIAL_TYPE: {"name": credential}}
    return node
