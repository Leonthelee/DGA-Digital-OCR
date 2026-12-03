"""Coverage of the input files in a design spec: nothing the inputs say may be silently lost.

Used by `check_design.py` when a design spec lists input files under `## Sources` in its README.

Three guarantees, from the strictest:
1. An input OpenAPI/Swagger contract is compared with the domain's `openapi.yaml`: every operation, `operationId`,
   parameter, response code, schema shape and security scope of the input must still be there. Only `servers` and
   documentation may differ. Extra operations in the output are allowed.
2. Every section (leaf heading) of a markdown input must be cited in the coverage ledger `coverage.md`, so each one was
   looked at and given a disposition: `covered` (where it went), `elsewhere` (it belongs to another domain, named in
   Where: inputs that describe several domains are cited by each domain's ledger), `excluded` (the owner decided,
   citing `interview`) or `open` (an open question; not allowed once the spec is approved).
3. Every non-contract input is cited in the ledger at least once.
"""

import re
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from urllib.request import url2pathname

import jsonref
import yaml

KINDS = {"requirement", "rule", "entity", "field", "scope", "error", "datasource", "operation", "other"}
DISPOSITIONS = {"covered", "elsewhere", "excluded", "open"}
DOMAIN_NAME = re.compile(r"[a-z]+")
HTTP_METHODS = {"get", "put", "post", "delete", "patch", "head", "options"}
CONTRACT_SUFFIXES = {".yaml", ".yml", ".json"}
HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
HEADING_NUMBER = re.compile(r"^(\d+(?:\.\d+)*)\.?\s+(.*)$")
RANGE = re.compile(r"§\s*(\d+(?:\.\d+)*)\s*[–-]\s*(\d+(?:\.\d+)*)")
BACKTICKED = re.compile(r"`([^`]+)`")
MAX_DEPTH = 6
IMPLICIT_CODES = {"422"}


# ------------------------------------------------------------------ OpenAPI comparison
def _load_uri(uri: str) -> Any:
    return yaml.safe_load(Path(url2pathname(urlsplit(uri).path)).read_text(encoding="utf-8"))


def _load_contract(path: Path) -> dict[str, Any] | None:
    """The contract with every `$ref` resolved, or None when the file is not an OpenAPI/Swagger document."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or not ({"openapi", "swagger"} & set(raw)):
        return None
    return dict(jsonref.replace_refs(raw, base_uri=path.resolve().as_uri(), loader=_load_uri))


def _operations(doc: dict[str, Any]) -> dict[tuple[str, str], tuple[dict[str, Any], dict[str, Any]]]:
    found = {}
    for path, item in doc.get("paths", {}).items():
        for method, op in item.items():
            if method in HTTP_METHODS and isinstance(op, dict):
                found[(method, path)] = (op, item)
    return found


def _parameters(op: dict[str, Any], item: dict[str, Any]) -> set[tuple[str, str, bool]]:
    declared = [*item.get("parameters", []), *op.get("parameters", [])]
    return {(p["name"], p["in"], bool(p.get("required", False))) for p in declared if "name" in p}


def _scopes(op: dict[str, Any], doc: dict[str, Any]) -> set[str]:
    requirements = op.get("security", doc.get("security", []))
    return {scope for requirement in requirements for scopes in requirement.values() for scope in scopes}


def _unwrap(schema: Any) -> Any:
    for key in ("allOf", "anyOf", "oneOf"):
        if isinstance(schema, dict) and key in schema:
            branches = [b for b in schema[key] if not (isinstance(b, dict) and b.get("type") == "null")]
            return _unwrap(branches[0]) if branches else {}
    return schema


def _shape(schema: Any, depth: int = 0) -> Any:
    schema = _unwrap(schema)
    if depth > MAX_DEPTH or not isinstance(schema, dict):
        return None
    if schema.get("properties"):
        return {
            "props": {k: _shape(v, depth + 1) for k, v in schema["properties"].items()},
            "required": sorted(schema.get("required", [])),
        }
    if schema.get("type") == "array" or "items" in schema:
        return {"items": _shape(schema.get("items", {}), depth + 1)}
    return None


def _schema(container: dict[str, Any] | None) -> Any:
    content = (container or {}).get("content", {})
    for media in ("application/json", "application/problem+json"):
        if media in content:
            return content[media].get("schema")
    return None


def _compare_operation(
    label: str, source_op: dict[str, Any], kept_op: dict[str, Any], docs: tuple, items: tuple
) -> list[str]:
    source_doc, kept_doc = docs
    source_item, kept_item = items
    problems = []
    if source_op.get("operationId") != kept_op.get("operationId"):
        problems.append(
            f"{label}: operationId changed {source_op.get('operationId')!r} -> {kept_op.get('operationId')!r}"
        )
    lost = _parameters(source_op, source_item) - _parameters(kept_op, kept_item)
    if lost:
        problems.append(f"{label}: parameters lost or changed {sorted(lost)}")
    missing = set(map(str, source_op.get("responses", {}))) - set(map(str, kept_op.get("responses", {})))
    if missing:
        problems.append(f"{label}: response codes lost {sorted(missing)}")
    lost_scopes = _scopes(source_op, source_doc) - _scopes(kept_op, kept_doc)
    if lost_scopes:  # adding scopes the input did not have is allowed; losing one is not
        problems.append(f"{label}: security scopes lost {sorted(lost_scopes)}")
    if "openapi" in source_doc and _shape(_schema(source_op.get("requestBody"))) != _shape(
        _schema(kept_op.get("requestBody"))
    ):
        problems.append(f"{label}: request body shape differs")
    return problems


def _compare_responses(label: str, source_op: dict[str, Any], kept_op: dict[str, Any]) -> list[str]:
    problems = []
    for code, response in source_op.get("responses", {}).items():
        kept = kept_op.get("responses", {}).get(code)
        if str(code).startswith("2") and kept is not None and _shape(_schema(response)) != _shape(_schema(kept)):
            problems.append(f"{label}: response {code} shape differs")
    return problems


def compare_contracts(source: Path, kept: Path) -> list[str]:
    """What the input contract says that `kept` (the domain's openapi.yaml) no longer says."""
    source_doc, kept_doc = _load_contract(source), _load_contract(kept)
    if source_doc is None or kept_doc is None:
        return []
    source_ops, kept_ops = _operations(source_doc), _operations(kept_doc)
    problems = []
    for key, (source_op, source_item) in sorted(source_ops.items()):
        label = f"{source.name}: {key[0].upper()} {key[1]}"
        if key not in kept_ops:
            problems.append(f"{label} is in the input but not in openapi.yaml")
            continue
        kept_op, kept_item = kept_ops[key]
        problems += _compare_operation(label, source_op, kept_op, (source_doc, kept_doc), (source_item, kept_item))
        problems += _compare_responses(label, source_op, kept_op)
    return problems


# ------------------------------------------------------------------ coverage ledger
def _heading_lines(lines: list[str]) -> dict[int, re.Match[str]]:
    """Line index -> heading match. Lines inside fenced code blocks are never headings."""
    in_code, found = False, {}
    for index, line in enumerate(lines):
        if line.strip().startswith("```"):
            in_code = not in_code
            continue
        match = None if in_code else HEADING.match(line)
        if match:
            found[index] = match
    return found


def _leaf_headings(text: str) -> list[tuple[str | None, str]]:
    """(section number or None, title) of every heading with content under it.

    A document with a single level-1 heading (its title) does not need the title itself cited, only its sections.
    """
    lines = text.splitlines()
    headings = _heading_lines(lines)
    only_title = sum(1 for m in headings.values() if len(m.group(1)) == 1) == 1
    found = []
    for index, match in headings.items():
        if (only_title and len(match.group(1)) == 1) or not _has_body(lines, headings, index):
            continue
        number = HEADING_NUMBER.match(match.group(2))
        found.append((number.group(1), number.group(2)) if number else (None, match.group(2)))
    return found


def _has_body(lines: list[str], headings: dict[int, re.Match[str]], index: int) -> bool:
    for position in range(index + 1, len(lines)):
        if position in headings:
            return False
        if lines[position].strip():
            return True
    return False


def _in_range(key: str, start: str, end: str) -> bool:
    key_parts, start_parts, end_parts = (list(map(int, p.split("."))) for p in (key, start, end))
    same_parent = key_parts[:-1] == start_parts[:-1] == end_parts[:-1]
    return same_parent and len(key_parts) == len(start_parts) and start_parts[-1] <= key_parts[-1] <= end_parts[-1]


def _cited(cells: str, key: str | None, title: str) -> bool:
    text = cells.lower()
    if title.lower() in text:
        return True
    if key is None:
        return False
    if re.search(rf"§\s*{re.escape(key)}(?!\.?\d)", text):
        return True
    return any(_in_range(key, a, b) for a, b in RANGE.findall(text) if "." in key or a.isdigit())


def _ledger_rows(coverage: str) -> list[list[str]]:
    from_table = [ln.strip() for ln in coverage.splitlines() if ln.strip().startswith("|")]
    rows = [[c.strip() for c in ln.strip("|").split("|")] for ln in from_table]
    body = [r for r in rows if not all(re.fullmatch(r":?-{2,}:?", c) for c in r)]
    return [r for r in body[1:] if len(r) >= 6]  # the first remaining row is the header


def _check_row(domain: str, row: list[str], design_files: set[str], req_ids: set[str], approved: bool) -> list[str]:
    item, source, kind, disposition, where, reason = row[:6]
    label = f"[{domain}/coverage.md] '{item[:40]}'"
    problems = []
    if kind not in KINDS:
        problems.append(f"{label}: Kind must be one of {sorted(KINDS)}")
    if disposition not in DISPOSITIONS:
        return [*problems, f"{label}: Disposition must be one of {sorted(DISPOSITIONS)}"]
    if not source:
        problems.append(f"{label}: Source is empty")
    if disposition == "covered":
        tokens = [t.split("#")[0] for t in BACKTICKED.findall(where)]
        if not any(t in req_ids or t in design_files for t in tokens):
            problems.append(f"{label}: 'covered' must name, in backticks, an existing REQ id or a design file in Where")
    if disposition == "elsewhere" and not any(DOMAIN_NAME.fullmatch(t) for t in BACKTICKED.findall(where)):
        problems.append(f"{label}: 'elsewhere' must name, in backticks, the domain it belongs to in Where")
    if disposition == "excluded" and "interview" not in reason.lower():
        problems.append(f"{label}: 'excluded' needs the owner's decision: cite `interview` in Reason")
    if disposition in {"excluded", "open"} and not reason:
        problems.append(f"{label}: '{disposition}' needs a Reason")
    if disposition == "open" and approved:
        problems.append(f"{label}: an approved spec cannot have 'open' items")
    return problems


def _check_source(domain: str, root: Path, source: str, rows: list[list[str]]) -> list[str]:
    path = root / source
    if not path.exists():
        return [f"[{domain}/README.md] source `{source}` does not exist"]
    if path.suffix in CONTRACT_SUFFIXES and _load_contract(path) is not None:
        return []  # compared against openapi.yaml instead
    cells = " ".join(row[1] for row in rows if path.name in row[1])
    if not cells:
        return [f"[{domain}/coverage.md] source `{source}` is not cited by any row"]
    if path.suffix not in {".md", ".markdown"}:
        return []
    return [
        f"[{domain}/coverage.md] {path.name}: section '{(key + ' ') if key else ''}{title}' is not cited in the ledger"
        for key, title in _leaf_headings(path.read_text(encoding="utf-8"))
        if not _cited(cells, key, title)
    ]


def check_coverage(domain: str, domain_dir: Path, sources: list[str], req_ids: set[str], approved: bool) -> list[str]:
    """All coverage problems of a domain built from `sources` (paths relative to the repository root)."""
    root = domain_dir.parents[2]
    problems: list[str] = []
    for source in sources:
        path = root / source
        if path.suffix in CONTRACT_SUFFIXES and path.exists():
            problems += [f"[{domain}/openapi.yaml] {p}" for p in compare_contracts(path, domain_dir / "openapi.yaml")]
    ledger = domain_dir / "coverage.md"
    if not ledger.is_file():
        return [*problems, f"[{domain}] coverage.md is missing: list every input item and where it went"]
    rows = _ledger_rows(ledger.read_text(encoding="utf-8"))
    design_files = {p.name for p in domain_dir.iterdir() if p.is_file()}
    for row in rows:
        problems += _check_row(domain, row, design_files, req_ids, approved)
    for source in sources:
        problems += _check_source(domain, root, source, rows)
    return problems
