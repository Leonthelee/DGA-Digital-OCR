"""Rules of node contracts: fixed failure policies, field and parameter bounds, content hashes, version order."""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from src.core.errors import FieldIssue
from src.domains.flows.canonical import canonical_json, sha256_hex
from src.domains.flows.errors import InvalidFieldError, InvalidParamsError
from src.domains.flows.models import (
    Determinism,
    FailurePolicy,
    FlowBranches,
    JsonValue,
    ModelRef,
    NewNodeContract,
    NodeKind,
    NodeRef,
)

ON_FAILURE: Mapping[NodeKind, FailurePolicy] = {
    NodeKind.PDF_INSPECT: FailurePolicy.FAIL,
    NodeKind.MODE_ROUTER: FailurePolicy.FAIL,
    NodeKind.OCR: FailurePolicy.FAIL,
    NodeKind.IMAGE_FINGERPRINT: FailurePolicy.FAIL,
    NodeKind.PDFA_VALIDATE: FailurePolicy.FAIL,
    NodeKind.ANTIVIRUS_SCAN: FailurePolicy.FAIL,
    NodeKind.CAPTURE_CHECK: FailurePolicy.REJECT,
    NodeKind.VISION_LAYOUT: FailurePolicy.FLAG,
    NodeKind.HTR: FailurePolicy.FLAG,
    NodeKind.AI_ANALYSIS: FailurePolicy.FLAG,
}
MODEL_KINDS = frozenset({NodeKind.VISION_LAYOUT, NodeKind.HTR, NodeKind.AI_ANALYSIS})
RASTER_KINDS = frozenset({NodeKind.VISION_LAYOUT, NodeKind.HTR})

NODE_ID_PATTERN = re.compile(r"^[a-z][a-zA-Z0-9]{1,39}$")
_VERSION_PATTERN = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
_SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
MAX_COMMENT_LENGTH = 500
MAX_SEED = 2_147_483_647
RASTER_DPI_RANGE = (72, 300)
DEVICES = frozenset({"cpu", "cuda"})

VISION_CLASSES = (
    "handwriting",
    "oldHandwriting",
    "typewritten",
    "stamp",
    "seal",
    "signature",
    "table",
    "drawing",
    "damage",
)


@dataclass(frozen=True, slots=True)
class ParamSpec:
    """Bounds of one parameter. `type` is `int`, `number`, `bool`, `str`, `sha256` or `list`."""

    type: str
    minimum: float | None = None
    maximum: float | None = None
    choices: tuple[str, ...] | None = None
    multiple_of: int | None = None
    min_items: int | None = None
    subset_of: tuple[str, ...] | None = None


# specs/design/flows/model.md, "Bounds per node kind". Change a bound here and nowhere else.
PARAMS: Mapping[NodeKind, Mapping[str, ParamSpec]] = {
    NodeKind.PDF_INSPECT: {},
    NodeKind.IMAGE_FINGERPRINT: {},
    NodeKind.PDFA_VALIDATE: {},
    NodeKind.ANTIVIRUS_SCAN: {},
    NodeKind.VISION_LAYOUT: {
        "rasterDpi": ParamSpec("int", 72, 300),
        "imageSize": ParamSpec("int", 320, 2048, multiple_of=32),
        "confidenceThreshold": ParamSpec("number", 0.05, 0.95),
        "iouThreshold": ParamSpec("number", 0.3, 0.9),
        "classes": ParamSpec("list", min_items=1, subset_of=VISION_CLASSES),
    },
    NodeKind.MODE_ROUTER: {
        "oldHandwritingPageShare": ParamSpec("number", 0.01, 1),
        "defaultMode": ParamSpec("str", choices=("normalized", "oldHandwriting")),
        "allowCallerMode": ParamSpec("bool"),
    },
    NodeKind.CAPTURE_CHECK: {
        "minDpi": ParamSpec("int", 300, 1200),
        "fineDetailMinDpi": ParamSpec("int", 600, 1200),
        "allowedColorModes": ParamSpec("list", min_items=1, subset_of=("gray8", "rgb24")),
        "requirePortrait": ParamSpec("bool"),
        "dpiTolerancePercent": ParamSpec("number", 0, 1),
    },
    NodeKind.OCR: {
        "language": ParamSpec("str", choices=("spa",)),
        "pdfaLevel": ParamSpec("str", choices=("2b",)),
    },
    NodeKind.HTR: {
        "language": ParamSpec("str", choices=("spa",)),
        "rasterDpi": ParamSpec("int", 150, 600),
        "minLineConfidence": ParamSpec("number", 0, 1),
        "regions": ParamSpec("list", min_items=1, subset_of=("handwriting", "oldHandwriting")),
    },
    NodeKind.AI_ANALYSIS: {
        "promptSha256": ParamSpec("sha256"),
        "temperature": ParamSpec("number", 0, 0),
        "maxOutputTokens": ParamSpec("int", 256, 4096),
        "fields": ParamSpec(
            "list",
            min_items=1,
            subset_of=("documentDate", "fileNumber", "parties", "documentType", "region", "summary"),
        ),
    },
}


def _type_problem(spec: ParamSpec, value: object) -> str | None:
    match spec.type:
        case "int":
            ok = isinstance(value, int) and not isinstance(value, bool)
        case "number":
            ok = isinstance(value, int | float) and not isinstance(value, bool)
        case "bool":
            ok = isinstance(value, bool)
        case "str" | "sha256":
            ok = isinstance(value, str)
        case _:
            ok = isinstance(value, list) and all(isinstance(item, str) for item in value)
    return None if ok else f"must be of type {spec.type}"


def _bound_problem(spec: ParamSpec, value: object) -> str | None:
    if isinstance(value, int | float) and not isinstance(value, bool):
        if spec.minimum is not None and value < spec.minimum:
            return f"must be at least {spec.minimum}"
        if spec.maximum is not None and value > spec.maximum:
            return f"must be at most {spec.maximum}"
        if spec.multiple_of is not None and int(value) % spec.multiple_of:
            return f"must be a multiple of {spec.multiple_of}"
    if spec.choices is not None and value not in spec.choices:
        return f"must be one of {', '.join(spec.choices)}"
    if spec.type == "sha256" and not (isinstance(value, str) and _SHA256_PATTERN.match(value)):
        return "must be 64 lowercase hexadecimal characters"
    if isinstance(value, list):
        return _list_problem(spec, value)
    return None


def _list_problem(spec: ParamSpec, value: list[object]) -> str | None:
    if spec.min_items is not None and len(value) < spec.min_items:
        return f"must have at least {spec.min_items} item"
    if len(set(map(str, value))) != len(value):
        return "must not repeat items"
    if spec.subset_of is not None and any(item not in spec.subset_of for item in value):
        return f"items must be among {', '.join(spec.subset_of)}"
    return None


def validate_params(kind: NodeKind, params: Mapping[str, object]) -> dict[str, JsonValue]:
    specs = PARAMS[kind]
    issues = [FieldIssue(f"/params/{key}", "unknown parameter") for key in params if key not in specs]
    for key, spec in specs.items():
        if key not in params:
            issues.append(FieldIssue(f"/params/{key}", "is required"))
            continue
        problem = _type_problem(spec, params[key]) or _bound_problem(spec, params[key])
        if problem:
            issues.append(FieldIssue(f"/params/{key}", problem))
    if kind == NodeKind.CAPTURE_CHECK and _fine_detail_below_minimum(params, issues):
        issues.append(FieldIssue("/params/fineDetailMinDpi", "must not be lower than minDpi"))
    if issues:
        raise InvalidParamsError(issues)
    return {key: _json(params[key]) for key in specs}


def _fine_detail_below_minimum(params: Mapping[str, object], issues: list[FieldIssue]) -> bool:
    """Only compared when both values passed their own checks, so one bad value gives one issue."""
    if any(issue.field in {"/params/minDpi", "/params/fineDetailMinDpi"} for issue in issues):
        return False
    return _as_number(params["fineDetailMinDpi"]) < _as_number(params["minDpi"])


def _as_number(value: object) -> float:
    return float(value) if isinstance(value, int | float) else 0.0


def _json(value: object) -> JsonValue:
    if isinstance(value, list):
        return [_json(item) for item in value]
    if isinstance(value, str | int | float | bool) or value is None:
        return value
    raise TypeError(type(value).__name__)  # unreachable: validated above


def _field_issues(new: NewNodeContract, max_timeout_seconds: int) -> list[FieldIssue]:
    issues: list[FieldIssue] = []
    if not NODE_ID_PATTERN.match(new.node_id):
        issues.append(FieldIssue("/nodeId", "must match ^[a-z][a-zA-Z0-9]{1,39}$"))
    if not _VERSION_PATTERN.match(new.version):
        issues.append(FieldIssue("/version", "must be MAJOR.MINOR.PATCH without leading zeros"))
    if new.comment is not None and not 1 <= len(new.comment) <= MAX_COMMENT_LENGTH:
        issues.append(FieldIssue("/comment", f"must have 1 to {MAX_COMMENT_LENGTH} characters"))
    if not 1 <= new.timeout_seconds <= max_timeout_seconds:
        issues.append(FieldIssue("/timeoutSeconds", f"must be between 1 and {max_timeout_seconds}"))
    issues.extend(_determinism_issues(new.kind, new.determinism))
    issues.extend(_model_issues(new.kind, new.model))
    if new.kind == NodeKind.AI_ANALYSIS and new.params.get("temperature") != 0:
        issues.append(FieldIssue("/params/temperature", "must be 0"))
    return issues


def _determinism_issues(kind: NodeKind, determinism: Determinism | None) -> list[FieldIssue]:
    if determinism is None:
        return [FieldIssue("/determinism", "is required")]
    issues = []
    if determinism.deterministic is not True:
        issues.append(FieldIssue("/determinism/deterministic", "must be true"))
    if not 0 <= determinism.seed <= MAX_SEED:
        issues.append(FieldIssue("/determinism/seed", f"must be between 0 and {MAX_SEED}"))
    if determinism.device not in DEVICES:
        issues.append(FieldIssue("/determinism/device", "must be cpu or cuda"))
    dpi = determinism.raster_dpi
    if kind not in RASTER_KINDS and dpi is not None:
        issues.append(FieldIssue("/determinism/rasterDpi", "only for kinds that render pages"))
    if kind in RASTER_KINDS and (dpi is None or not RASTER_DPI_RANGE[0] <= dpi <= RASTER_DPI_RANGE[1]):
        issues.append(FieldIssue("/determinism/rasterDpi", "must be between 72 and 300"))
    return issues


def _model_issues(kind: NodeKind, model: ModelRef | None) -> list[FieldIssue]:
    if kind in MODEL_KINDS and model is None:
        return [FieldIssue("/model", "is required for this kind")]
    if kind not in MODEL_KINDS and model is not None:
        return [FieldIssue("/model", "is not allowed for this kind")]
    if model is not None and not _SHA256_PATTERN.match(model.weights_sha256):
        return [FieldIssue("/model/weightsSha256", "must be 64 lowercase hexadecimal characters")]
    return []


def validate_new_contract(new: NewNodeContract, max_timeout_seconds: int) -> dict[str, JsonValue]:
    """Checks the top-level fields (FLOW-422-001), then the parameters (FLOW-422-002); returns the parameters."""
    issues = _field_issues(new, max_timeout_seconds)
    if issues:
        raise InvalidFieldError(issues)
    return validate_params(new.kind, new.params)


def _model_json(model: ModelRef | None) -> JsonValue:
    if model is None:
        return None
    return {"name": model.name, "weightsSha256": model.weights_sha256, "license": model.license}


def _determinism_json(determinism: Determinism | None) -> JsonValue:
    if determinism is None:
        return None
    return {
        "seed": determinism.seed,
        "device": determinism.device,
        "deterministic": determinism.deterministic,
        "rasterDpi": determinism.raster_dpi,
    }


def node_content_sha256(
    node_id: str,
    kind: NodeKind,
    version: str,
    params: Mapping[str, JsonValue],
    model: ModelRef | None,
    determinism: Determinism | None,
    timeout_seconds: int,
    on_failure: FailurePolicy,
) -> str:
    content: JsonValue = {
        "nodeId": node_id,
        "kind": kind.value,
        "version": version,
        "params": dict(params),
        "model": _model_json(model),
        "determinism": _determinism_json(determinism),
        "timeoutSeconds": timeout_seconds,
        "onFailure": on_failure.value,
    }
    return sha256_hex(canonical_json(content))


def _refs(refs: Sequence[NodeRef]) -> JsonValue:
    return [{"nodeId": ref.node_id, "version": ref.version} for ref in refs]


def flow_content_sha256(
    flow_id: str, version: str, head: Sequence[NodeRef], branches: FlowBranches, tail: Sequence[NodeRef]
) -> str:
    content: JsonValue = {
        "flowId": flow_id,
        "version": version,
        "head": _refs(head),
        "branches": {"normalized": _refs(branches.normalized), "oldHandwriting": _refs(branches.old_handwriting)},
        "tail": _refs(tail),
    }
    return sha256_hex(canonical_json(content))


def is_valid_version(text: str) -> bool:
    return _VERSION_PATTERN.match(text) is not None


def parse_version(text: str) -> tuple[int, int, int]:
    major, minor, patch = (int(part) for part in text.split("."))
    return major, minor, patch


def compare_versions(a: str, b: str) -> int:
    """Negative, zero or positive as `a` is lower, equal or greater than `b`, comparing integers."""
    left, right = parse_version(a), parse_version(b)
    return (left > right) - (left < right)
