"""SHA-256 of each request as received: two requests with one idempotency key are the same only if these match."""

from collections.abc import Sequence

from src.domains.flows.canonical import canonical_json, sha256_hex
from src.domains.flows.models import JsonValue, ModelRef, NewDecision, NewFlow, NewNodeContract, NodeRef


def _model(model: ModelRef | None) -> JsonValue:
    if model is None:
        return None
    return {"name": model.name, "weightsSha256": model.weights_sha256, "license": model.license}


def node_request_sha256(new: NewNodeContract) -> str:
    determinism: JsonValue = None
    if new.determinism is not None:
        determinism = {
            "seed": new.determinism.seed,
            "device": new.determinism.device,
            "deterministic": new.determinism.deterministic,
            "rasterDpi": new.determinism.raster_dpi,
        }
    content: JsonValue = {
        "nodeId": new.node_id,
        "kind": new.kind.value,
        "version": new.version,
        "params": dict(new.params),
        "model": _model(new.model),
        "determinism": determinism,
        "timeoutSeconds": new.timeout_seconds,
        "comment": new.comment,
    }
    return sha256_hex(canonical_json(content))


def _refs(refs: Sequence[NodeRef]) -> JsonValue:
    return [{"nodeId": ref.node_id, "version": ref.version} for ref in refs]


def flow_request_sha256(new: NewFlow) -> str:
    content: JsonValue = {
        "flowId": new.flow_id,
        "version": new.version,
        "head": _refs(new.head),
        "branches": {
            "normalized": _refs(new.branches.normalized),
            "oldHandwriting": _refs(new.branches.old_handwriting),
        },
        "tail": _refs(new.tail),
        "comment": new.comment,
    }
    return sha256_hex(canonical_json(content))


def decision_request_sha256(decision: NewDecision) -> str:
    return sha256_hex(canonical_json({"decision": decision.decision.value, "comment": decision.comment}))
