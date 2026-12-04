"""Verifies SDD traceability.

For each domain in specs/design/<domain>/ it fails (exit 1) if:
  - specs/implementation/<domain>/index.md does not exist (the only fixed file of an implementation spec)
  - a REQ-XXX-NNN defined in any design `.md` file appears nowhere in the implementation folder
  - a REQ-XXX-NNN is not referenced by any test (@pytest.mark.req("REQ-..."))
  - an operationId of openapi.yaml appears nowhere in the implementation folder
Design specs are segmented for people; implementation specs have a free layout chosen for the implementing
agent, so only coverage is checked here, not file names. Ignores specs/design/_template.
"""

import importlib.util
import re
import sys
from pathlib import Path
from types import ModuleType

import yaml

ROOT = Path(__file__).resolve().parents[1]
REQ_RE = re.compile(r"\bREQ-[A-Z]+-\d{3}\b")
IMPLEMENTATION_SUFFIXES = {".md", ".yaml", ".yml", ".json"}


def _read_all(folder: Path, suffixes: set[str]) -> str:
    files = sorted(p for p in folder.rglob("*") if p.is_file() and p.suffix in suffixes)
    return "\n".join(p.read_text(encoding="utf-8") for p in files)


def _operation_ids(contract: Path) -> list[tuple[str, str]]:
    """(operationId, "METHOD /path") for every operation of the contract."""
    doc = yaml.safe_load(contract.read_text(encoding="utf-8"))
    found = []
    for path, item in doc.get("paths", {}).items():
        for method, op in item.items():
            if isinstance(op, dict) and op.get("operationId"):
                found.append((op["operationId"], f"{method.upper()} {path}"))
    return found


def check_domain(root: Path, design: Path, tests_text: str) -> list[str]:
    name = design.name
    impl_dir = root / "specs" / "implementation" / name
    if not (impl_dir / "index.md").is_file():
        return [f"[{name}] specs/implementation/{name}/index.md does not exist"]

    impl = _read_all(impl_dir, IMPLEMENTATION_SUFFIXES)
    problems: list[str] = []

    reqs = sorted(set(REQ_RE.findall(_read_all(design, {".md"}))))
    if not reqs:
        problems.append(f"[{name}] specs/design/{name}/ does not define any REQ-XXX-NNN")
    for req in reqs:
        if req not in impl:
            problems.append(f"[{name}] {req} does not appear in specs/implementation/{name}/")
        if req not in tests_text:
            problems.append(f"[{name}] {req} has no test covering it")

    contract = design / "openapi.yaml"
    if contract.exists():
        for operation_id, label in _operation_ids(contract):
            if operation_id not in impl:
                problems.append(
                    f"[{name}] operationId {operation_id} ({label}) does not appear in specs/implementation/{name}/"
                )
    return problems


def check_traceability(root: Path) -> list[str]:
    design_root = root / "specs" / "design"
    domains = sorted(d for d in design_root.iterdir() if d.is_dir() and not d.name.startswith("_"))
    tests_text = "\n".join(p.read_text(encoding="utf-8") for p in (root / "tests").rglob("*.py"))
    return [problem for design in domains for problem in check_domain(root, design, tests_text)]


def _in_progress() -> ModuleType:
    """`scripts/in_progress.py`, loaded by path so the script works both as a command and imported by a test."""
    spec = importlib.util.spec_from_file_location("in_progress", Path(__file__).with_name("in_progress.py"))
    if spec is None or spec.loader is None:
        raise ImportError("scripts/in_progress.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def blocking_and_pending(root: Path) -> tuple[list[str], list[str]]:
    """(problems that fail, plus stale entries of the in-progress list; problems recorded as pending)."""
    in_progress = _in_progress()
    work = in_progress.load(root)
    blocking, pending = in_progress.split(check_traceability(root), work)
    stale = [p for p in in_progress.stale(work, in_progress.collect_done(root)) if "REQ-" in p or "domain '" in p]
    return blocking + stale, pending


def main() -> int:
    blocking, pending = blocking_and_pending(ROOT)
    if _in_progress().report(blocking, pending, "Incomplete traceability:"):
        return 1
    print("Traceability OK.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
