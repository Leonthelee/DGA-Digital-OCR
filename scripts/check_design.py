"""Validates the segmented design specs in specs/design/<domain>/ before anything is built from them.

Usage: `uv run python scripts/check_design.py [--require-approved] [domain ...]`
Exit code 1 if any spec is incomplete or inconsistent. With `--require-approved` the spec status must also be
`approved` (or `reference` for the demo) and the open questions must be resolved: that is the gate before `build-api`.

It checks what a tool can decide (files, tables, cross-file consistency with the OpenAPI contract). Whether the
requirements are *right* is still a human review. When the spec lists input files under `## Sources`, it also checks
that nothing in them was lost (see design_coverage.py). Ignores folders starting with "_" (_template, _shared).
"""

import importlib.util
import re
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
REQUIRED_FILES = (
    "README.md",
    "requirements.md",
    "model.md",
    "security.md",
    "data-sources.md",
    "errors.md",
    "dependencies.md",
    "local-environment.md",
    "openapi.yaml",
)
STATUSES = {"draft", "reviewed", "approved", "reference"}
APPROVED_STATUSES = {"approved", "reference"}
PRIORITIES = {"must", "should", "could"}
TECHNOLOGIES = ("mongo", "postgres", "sql server", "redis", "nats", "http", "in memory", "s3", "gcs", "smtp")
HTTP_METHODS = {"get", "put", "post", "delete", "patch", "head", "options"}
REQ_ID = re.compile(r"^REQ-([A-Z]{2,5})-(\d{3})$")
ERROR_CODE = re.compile(r"^([A-Z]{2,5})-(\d{3})-(\d{3})$")
SCOPE = re.compile(r"^[a-z]+(\.[a-z]+)+:[a-z]+$")
CODE_SPAN = re.compile(r"`[^`]*`")
BACKTICKED = re.compile(r"`([^`]+)`")
PLACEHOLDER = re.compile(r"<[A-Za-z][A-Za-z0-9 _/|.-]*>|\bTODO\b|\bTBD\b|\bXXX\b")
NO_OPEN_QUESTIONS = {"", "none", "none.", "n/a"}


def _section(text: str, heading: str) -> str:
    """The text under `## heading` up to the next `## `."""
    match = re.search(
        rf"^##\s+{re.escape(heading)}\s*$(.*?)(?=^##\s|\Z)", text, re.MULTILINE | re.DOTALL | re.IGNORECASE
    )
    return match.group(1).strip() if match else ""


def _table_rows(text: str) -> list[list[str]]:
    """Body rows of every markdown table in the text (header and separator rows dropped)."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip().startswith("|")]
    rows = [[c.strip() for c in ln.strip("|").split("|")] for ln in lines]
    is_separator = [all(re.fullmatch(r":?-{2,}:?", c) for c in row) for row in rows]
    body = []
    for index, row in enumerate(rows):
        next_is_separator = index + 1 < len(rows) and is_separator[index + 1]
        if not is_separator[index] and not next_is_separator:
            body.append(row)
    return body


def _tokens(cell: str) -> list[str]:
    return BACKTICKED.findall(cell)


def _operations(doc: dict[str, Any]) -> dict[str, dict[str, Any]]:
    found = {}
    for item in doc.get("paths", {}).values():
        for method, op in item.items():
            if method in HTTP_METHODS and isinstance(op, dict) and op.get("operationId"):
                found[op["operationId"]] = op
    return found


def _read(domain_dir: Path, name: str) -> str:
    return (domain_dir / name).read_text(encoding="utf-8")


def _status(readme: str) -> str:
    first_line = next((ln for ln in _section(readme, "Status").splitlines() if ln.strip()), "")
    words = re.findall(r"[a-z]+", first_line.lower())
    return words[0] if words else ""


def _check_files_and_placeholders(domain: str, domain_dir: Path) -> list[str]:
    problems = [f"[{domain}] {name} is missing" for name in REQUIRED_FILES if not (domain_dir / name).is_file()]
    for path in sorted(domain_dir.glob("*.md")):
        text = CODE_SPAN.sub("", path.read_text(encoding="utf-8"))
        problems.extend(
            f"[{domain}/{path.name}] unresolved placeholder '{m}'" for m in sorted(set(PLACEHOLDER.findall(text)))
        )
    return problems


def _check_readme(domain: str, readme: str, require_approved: bool) -> list[str]:
    status = _status(readme)
    if status not in STATUSES:
        return [f"[{domain}/README.md] Status must be one of {sorted(STATUSES)}, found '{status}'"]
    if require_approved and status not in APPROVED_STATUSES:
        return [f"[{domain}/README.md] Status is '{status}'; it must be approved before building"]
    return []


def _requirement_rows(requirements: str) -> list[list[str]]:
    return [row for row in _table_rows(requirements) if row and row[0].startswith("REQ-")]


def _check_requirements(domain: str, requirements: str, operations: dict[str, dict[str, Any]]) -> list[str]:
    rows = _requirement_rows(requirements)
    problems: list[str] = [] if rows else [f"[{domain}/requirements.md] defines no REQ-<PREFIX>-NNN requirement"]
    ids = [row[0] for row in rows]
    problems.extend(
        f"[{domain}/requirements.md] {i} is defined twice" for i in sorted({i for i in ids if ids.count(i) > 1})
    )
    referenced: set[str] = set()
    for row in rows:
        problems.extend(_check_requirement_row(domain, row, operations, referenced))
    problems.extend(
        f"[{domain}/requirements.md] operation {op} is not covered by any requirement"
        for op in sorted(set(operations) - referenced)
    )
    return problems


def _check_requirement_row(domain: str, row: list[str], operations: dict[str, Any], referenced: set[str]) -> list[str]:
    problems = []
    match = REQ_ID.match(row[0])
    if not match or match.group(1) == "XXX":
        problems.append(f"[{domain}/requirements.md] '{row[0]}' is not a valid REQ-<PREFIX>-NNN id")
    if len(row) < 4 or row[3].lower() not in PRIORITIES:
        problems.append(f"[{domain}/requirements.md] {row[0]}: priority must be one of {sorted(PRIORITIES)}")
    names = _tokens(row[2]) if len(row) > 2 else []
    if not names and (len(row) < 3 or row[2].strip().lower() != "all"):
        problems.append(f"[{domain}/requirements.md] {row[0]}: name the operation(s) in backticks, or write 'all'")
    for name in names:
        referenced.add(name)
        if name not in operations:
            problems.append(f"[{domain}/requirements.md] {row[0]}: operation `{name}` is not in openapi.yaml")
    return problems


def _contract_scopes(op: dict[str, Any]) -> set[str]:
    return {scope for requirement in op.get("security", []) for scopes in requirement.values() for scope in scopes}


def _check_security(domain: str, security: str, operations: dict[str, dict[str, Any]]) -> list[str]:
    problems = []
    table = {name: row for row in _table_rows(security) if row for name in _tokens(row[0])}
    for name, op in operations.items():
        if not op.get("security"):
            continue
        row = table.get(name)
        if row is None:
            problems.append(f"[{domain}/security.md] secured operation `{name}` has no row")
            continue
        declared = set(_tokens(row[1])) if len(row) > 1 else set()
        for scope in sorted(declared | _contract_scopes(op)):
            if not SCOPE.match(scope):
                problems.append(f"[{domain}/security.md] scope '{scope}' must look like <domain>.<resource>:<action>")
        if not _contract_scopes(op) <= declared:
            problems.append(
                f"[{domain}/security.md] `{name}`: scopes differ from openapi.yaml {sorted(_contract_scopes(op))}"
            )
    return problems


# Generic statuses (gateway or shared contract): they need no domain code of their own.
GENERIC_STATUSES = {"401", "403", "404", "405", "412", "415", "429", "500", "503"}


def _check_errors(domain: str, errors: str, operations: dict[str, dict[str, Any]]) -> list[str]:
    catalog_status = set()
    problems = []
    for row in _table_rows(errors):
        match = ERROR_CODE.match(row[0]) if row else None
        if match and len(row) > 1 and row[1].isdigit():
            catalog_status.add(row[1])
    declared = {
        str(c) for op in operations.values() for c in op.get("responses", {}) if str(c).isdigit() and int(c) >= 400
    }
    needed = declared - GENERIC_STATUSES
    if needed and not catalog_status:
        problems.append(f"[{domain}/errors.md] defines no error code like XXX-409-001")
    problems.extend(
        f"[{domain}/errors.md] the contract declares HTTP {c} but no error code has that status"
        for c in sorted(needed - catalog_status)
    )
    return problems


def _check_sources_and_questions(domain: str, sources: str, dependencies: str, status: str) -> list[str]:
    problems = []
    rows = [row for row in _table_rows(sources) if row and row[0]]
    if not rows:
        problems.append(f"[{domain}/data-sources.md] lists no data source")
    for row in rows:
        if not any(tech in " ".join(row[1:2]).lower() for tech in TECHNOLOGIES):
            problems.append(f"[{domain}/data-sources.md] '{row[0]}': technology must be one of {list(TECHNOLOGIES)}")
    open_questions = _section(dependencies, "Open questions").strip().lower()
    if status in APPROVED_STATUSES and open_questions not in NO_OPEN_QUESTIONS:
        problems.append(f"[{domain}/dependencies.md] open questions must be resolved before approval")
    return problems


def _check_contract(domain: str, doc: dict[str, Any]) -> list[str]:
    problems = []
    if not str(doc.get("openapi", "")).startswith("3.1"):
        problems.append(f"[{domain}/openapi.yaml] must be OpenAPI 3.1")
    info = doc.get("info", {})
    if not info.get("title") or not info.get("version"):
        problems.append(f"[{domain}/openapi.yaml] info.title and info.version are required")
    server = ((doc.get("servers") or [{}])[0]).get("url")
    if server != f"/{domain}/v1":
        problems.append(f"[{domain}/openapi.yaml] servers[0].url must be '/{domain}/v1', found '{server}'")
    for name, op in _operations(doc).items():
        missing = [key for key in ("summary", "tags", "responses") if not op.get(key)]
        if missing:
            problems.append(f"[{domain}/openapi.yaml] {name}: missing {', '.join(missing)}")
    uses_security = any(op.get("security") for op in _operations(doc).values())
    if uses_security and not doc.get("components", {}).get("securitySchemes"):
        problems.append(f"[{domain}/openapi.yaml] operations use security but components.securitySchemes is empty")
    return problems


def _source_paths(readme: str) -> list[str]:
    """Paths listed (in backticks) under `## Sources` in the README; empty when the section is empty or `None`."""
    section = _section(readme, "Sources")
    if section.strip().lower() in NO_OPEN_QUESTIONS:
        return []
    return [path for line in section.splitlines() if line.lstrip().startswith("-") for path in _tokens(line)[:1]]


def _sibling(name: str) -> Any:
    """A module that lives next to this script (scripts/ is not a package)."""
    path = Path(__file__).with_name(f"{name}.py")
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _coverage_module() -> Any:
    return _sibling("design_coverage")


def _check_provenance(domain: str, domain_dir: Path, readme: str, requirements: str, status: str) -> list[str]:
    """A spec built from input files: they exist, every requirement cites one, and nothing in them was lost."""
    sources = _source_paths(readme)
    if not sources:
        return []
    root = domain_dir.parents[2]
    problems = [f"[{domain}/README.md] source `{p}` does not exist" for p in sources if not (root / p).exists()]
    names = [Path(p).name for p in sources]
    rows = _requirement_rows(requirements)
    for row in rows:
        cell = row[4] if len(row) > 4 else ""
        if not any(name in cell for name in names):
            problems.append(f"[{domain}/requirements.md] {row[0]}: the Source column must cite one of the Sources")
    req_ids = {row[0] for row in rows}
    existing = [p for p in sources if (root / p).exists()]
    problems += _coverage_module().check_coverage(domain, domain_dir, existing, req_ids, status == "approved")
    return problems


def check_domain(domain_dir: Path, require_approved: bool = False) -> list[str]:
    domain = domain_dir.name
    problems = _check_files_and_placeholders(domain, domain_dir)
    if not re.fullmatch(r"[a-z]+", domain):
        problems.append(f"[{domain}] the domain folder must be one lowercase word, no hyphens")
    if any(not (domain_dir / name).is_file() for name in REQUIRED_FILES):
        return problems  # the content checks below need every file
    readme = _read(domain_dir, "README.md")
    doc = yaml.safe_load(_read(domain_dir, "openapi.yaml")) or {}
    operations = _operations(doc)
    status = _status(readme)
    problems += _check_readme(domain, readme, require_approved)
    problems += _check_contract(domain, doc)
    problems += _check_requirements(domain, _read(domain_dir, "requirements.md"), operations)
    problems += _check_provenance(domain, domain_dir, readme, _read(domain_dir, "requirements.md"), status)
    problems += _check_security(domain, _read(domain_dir, "security.md"), operations)
    problems += _sibling("design_environment").check_environment(
        domain, _read(domain_dir, "local-environment.md"), _read(domain_dir, "data-sources.md")
    )
    problems += _check_errors(domain, _read(domain_dir, "errors.md"), operations)
    problems += _check_sources_and_questions(
        domain, _read(domain_dir, "data-sources.md"), _read(domain_dir, "dependencies.md"), status
    )
    return problems


def _req_prefix(domain_dir: Path) -> str | None:
    path = domain_dir / "requirements.md"
    match = re.search(r"REQ-([A-Z]{2,5})-\d{3}", path.read_text(encoding="utf-8")) if path.is_file() else None
    return match.group(1) if match else None


def check_design(root: Path, require_approved: bool = False, only: list[str] | None = None) -> list[str]:
    design = root / "specs" / "design"
    domains = sorted(d for d in design.iterdir() if d.is_dir() and not d.name.startswith("_"))
    problems: list[str] = []
    prefixes: dict[str, str] = {}
    for domain_dir in domains:
        prefix = _req_prefix(domain_dir)
        if prefix and prefix in prefixes:
            problems.append(f"[{domain_dir.name}] REQ prefix {prefix} is already used by '{prefixes[prefix]}'")
        elif prefix:
            prefixes[prefix] = domain_dir.name
        if only is None or domain_dir.name in only:
            problems += check_domain(domain_dir, require_approved)
    return problems


def main() -> int:
    arguments = sys.argv[1:]
    require_approved = "--require-approved" in arguments
    only = [a for a in arguments if not a.startswith("--")] or None
    problems = check_design(ROOT, require_approved, only)
    if problems:
        print("Design specs are not ready:")
        print("\n".join(f"  - {p}" for p in problems))
        return 1
    print("Design specs OK.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
