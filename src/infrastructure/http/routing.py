"""Helpers to describe where a request was routed, for logs and metrics (low cardinality, never the raw URL)."""

from collections.abc import MutableMapping
from typing import Any


def route_template(scope: MutableMapping[str, Any]) -> str:
    """`/hello/v1/greetings/{name}`: the mount prefix plus the route template, or `unmatched`."""
    path = getattr(scope.get("route"), "path", None)
    if path is None:
        return "unmatched"
    return f"{scope.get('root_path', '')}{path}"


def domain_of(scope: MutableMapping[str, Any]) -> str | None:
    """The domain a request was mounted under (`hello` for `/hello/v1/...`), or None at the root."""
    first = str(scope.get("root_path", "")).strip("/").split("/")[0]
    return first or None
