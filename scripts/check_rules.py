"""Mechanical checks of the project rules that ruff, mypy and import-linter cannot see.

Usage: `uv run python scripts/check_rules.py`. Exit code 1 if any rule is broken. Every message starts with the rule
it enforces (`<rule file>#<number>`), so a failure points at the text of the rule. The map of which rule is enforced by
which tool lives in `.claude/rules/enforcement.md`.
"""

import ast
import importlib.util
import re
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]

PLURAL_EXCEPTIONS = {"series", "species", "news", "data", "metadata", "statistics", "analytics", "status"}
# Verbs an operationId may start with. Extend it when a real operation needs another verb.
OPERATION_VERBS = (
    ("get", "list", "create", "update", "replace", "upsert", "delete", "search", "count", "export", "import")
    + ("validate", "cancel", "approve", "reject", "submit", "publish", "calculate", "confirm", "verify", "resolve")
    + ("convert", "issue", "file", "assign", "close", "reopen", "send", "register")
)
SPANISH_CHARACTERS = re.compile("[áéíóúüñÁÉÍÓÚÜÑ¿¡]")
ALLOWED_SPANISH = ("Dirección General de Aguas", "ClaveÚnica")
FORBIDDEN_MODULE_NAMES = {"utils.py", "helpers.py", "common.py", "misc.py"}
SNAKE_CASE = re.compile(r"^[a-z0-9_]+(\.[a-z0-9]+)?$")
HARDCODED_TIMEOUT = re.compile(r"\btimeout\w*\s*=\s*\d|asyncio\.timeout\(\s*\d|anyio\.fail_after\(\s*\d")
ERROR_ROW = re.compile(r"^\|\s*([A-Z]{2,5})-(\d{3})-(\d{3})\s*\|\s*(\d{3})\s*\|", re.MULTILINE)
SUCCESS_CODES = {"get": {"200"}, "post": {"201", "202"}, "put": {"200", "204"}, "patch": {"200"}, "delete": {"204"}}
# Decided by the owner of `documents`: createUpload answers 200 in both outcomes (pending and completed), because
# only the last call produces a file and it has no URL to announce in `Location`. Registered for this one
# operation, never as a blanket ignore. The owner also decided that createMove answers 200 even when some items
# fail, because the result of each item travels in `results` and no resource with its own URL is created
# (`Location` has nothing to point at).
# createDownload is a POST only because a list of ids does not fit a URL: it creates nothing, so it answers 200 with
# the content and has no `Location`.
POST_200_EXCEPTIONS = {
    ("documents", "createUpload"),
    ("documents", "createMove"),
    ("documents", "createDownload"),
}
HTTP_METHODS = {"get", "put", "post", "delete", "patch", "head", "options"}


def _contracts(root: Path) -> list[Path]:
    # Folders starting with "_" (_template, _shared) are not domains.
    return sorted(p for p in (root / "specs" / "design").glob("*/openapi.yaml") if not p.parent.name.startswith("_"))


def _design_domains(root: Path) -> list[Path]:
    return sorted(d for d in (root / "specs" / "design").iterdir() if d.is_dir() and not d.name.startswith("_"))


def _text_files(root: Path, folders: tuple[str, ...], suffixes: tuple[str, ...]) -> list[Path]:
    found: list[Path] = []
    for folder in folders:
        base = root / folder
        if base.is_file():
            found.append(base)
        elif base.is_dir():
            found.extend(
                p for p in base.rglob("*") if p.is_file() and p.suffix in suffixes and "__pycache__" not in p.parts
            )
    return sorted(found)


# ------------------------------------------------------------------ api-design.md and openapi.md
def _follow_ref(doc: dict[str, Any], base: Path, ref: str) -> tuple[dict[str, Any], dict[str, Any], Path]:
    """Resolve a local (`#/a/b`) or relative-file (`../shared.yaml#/a/b`) reference."""
    file_part, _, fragment = ref.partition("#")
    if file_part:
        base = (base.parent / file_part).resolve()
        doc = yaml.safe_load(base.read_text(encoding="utf-8")) if base.is_file() else {}
    node: Any = doc
    for part in (p for p in fragment.split("/") if p):
        node = node.get(part, {}) if isinstance(node, dict) else {}
    return (node if isinstance(node, dict) else {}), doc, base


def _resolve_response(doc: dict[str, Any], contract: Path, response: dict[str, Any]) -> dict[str, Any]:
    for _ in range(5):  # a response can reference another response
        ref = response.get("$ref")
        if not ref:
            break
        response, doc, contract = _follow_ref(doc, contract, ref)
    return response


def _check_path(domain: str, path: str) -> list[str]:
    problems = []
    static = [s for s in path.split("/") if s and not s.startswith("{")]
    for segment in static:
        if not re.fullmatch(r"[a-z0-9]+", segment):
            problems.append(
                f"[api-design#3] {domain}: path segment '{segment}' in {path} must be lowercase letters and digits"
            )
        elif not segment.endswith("s") and segment not in PLURAL_EXCEPTIONS:
            problems.append(f"[api-design#1] {domain}: path segment '{segment}' in {path} must be a plural noun")
    if len(static) > 3:
        problems.append(f"[api-design#4] {domain}: {path} is nested too deep (at most a collection plus two levels)")
    return problems


def _check_operation(
    doc: dict[str, Any], contract: Path, domain: str, path: str, method: str, op: dict[str, Any]
) -> list[str]:
    where = f"{domain}: {method.upper()} {path}"
    problems = []
    operation_id = str(op.get("operationId", ""))
    if not re.fullmatch(r"[a-z]+([A-Z][a-z0-9]*)*", operation_id) or not operation_id.startswith(
        tuple(OPERATION_VERBS)
    ):
        problems.append(f"[api-design#11] {where}: operationId '{operation_id}' must be a camelCase verb + object")
    for param in op.get("parameters", []):
        if param.get("in") == "query" and not re.fullmatch(r"[a-z]+(\.[a-z]+)*", param["name"]):
            problems.append(f"[api-design#8] {where}: query parameter '{param['name']}' must be single lowercase words")
    codes = {str(c) for c in op.get("responses", {})}
    accepted = set(SUCCESS_CODES.get(method, set()))
    if method == "post" and (domain, operation_id) in POST_200_EXCEPTIONS:
        accepted.add("200")
    if method in SUCCESS_CODES and not codes & accepted:
        problems.append(f"[api-design#11] {where}: needs one of the success statuses {sorted(accepted)}")
    if op.get("security") and not {"401", "403"} <= codes:
        problems.append(f"[api-design#15] {where}: a secured operation must document 401 and 403")
    for code, response in op.get("responses", {}).items():
        content = _resolve_response(doc, contract, response).get("content", {})
        if int(code) >= 400 and "application/problem+json" not in content:
            problems.append(f"[errors#6] {where}: response {code} must use application/problem+json")
    return problems


def check_contracts(root: Path) -> list[str]:
    problems: list[str] = []
    for contract in _contracts(root):
        domain = contract.parent.name
        doc = yaml.safe_load(contract.read_text(encoding="utf-8"))
        server = ((doc.get("servers") or [{}])[0]).get("url", "")
        if not re.fullmatch(rf"/{re.escape(domain)}/v1", server):
            problems.append(f"[api-design#6] {domain}: servers[0].url must be '/{domain}/v1', not '{server}'")
        for path, item in doc.get("paths", {}).items():
            problems.extend(_check_path(domain, path))
            for method, op in item.items():
                if method in HTTP_METHODS and isinstance(op, dict):
                    problems.extend(_check_operation(doc, contract, domain, path, method, op))
    return problems


# ------------------------------------------------------------------ errors.md and api-design.md #14
def check_error_catalogs(root: Path) -> list[str]:
    problems: list[str] = []
    tests_text = "\n".join(p.read_text(encoding="utf-8") for p in (root / "tests").rglob("*.py"))
    for design in _design_domains(root):
        catalog = design / "errors.md"
        if not catalog.exists():
            problems.append(f"[errors#2] {design.name}: specs/design/{design.name}/errors.md does not exist")
            continue
        rows = ERROR_ROW.findall(catalog.read_text(encoding="utf-8"))
        codes = [f"{prefix}-{http}-{seq}" for prefix, http, seq, _ in rows]
        problems.extend(
            f"[api-design#14] {design.name}: code {c} is defined twice"
            for c in sorted({c for c in codes if codes.count(c) > 1})
        )
        problems.extend(
            f"[errors#2] {design.name}: code {p}-{h}-{s} says HTTP {h} but its row says {col}"
            for p, h, s, col in rows
            if h != col
        )
        if len({prefix for prefix, *_ in rows}) > 1:
            problems.append(f"[errors#2] {design.name}: all codes of a domain must share one prefix")
        problems.extend(f"[errors#11] {design.name}: error code {c} has no test" for c in codes if c not in tests_text)
    return problems


# ------------------------------------------------------------------ conventions.md, coding.md
def check_naming(root: Path) -> list[str]:
    problems: list[str] = []
    for folder in ("src", "tests", "scripts", "migrations"):
        base = root / folder
        for path in sorted(base.rglob("*")) if base.is_dir() else []:
            if "__pycache__" in path.parts or path.name in {"__init__.py", ".gitkeep"}:
                continue
            if not SNAKE_CASE.fullmatch(path.name):
                problems.append(f"[conventions#naming] {path.relative_to(root)} must be snake_case")
            if path.name in FORBIDDEN_MODULE_NAMES:
                problems.append(f"[coding#15] {path.relative_to(root)}: generic module names are forbidden")
    return problems


def check_language(root: Path) -> list[str]:
    problems: list[str] = []
    files = _text_files(
        root,
        # Root presentation documents (README, CHANGELOG, SECURITY, AUTHORS) are in Spanish on purpose (conventions#1).
        ("src", "tests", "scripts", ".claude", "specs/implementation", "CLAUDE.md"),
        (".py", ".md", ".js", ".yaml", ".toml"),
    )
    for path in files:
        if path.name == "check_rules.py":
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            cleaned = line
            for allowed in ALLOWED_SPANISH:
                cleaned = cleaned.replace(allowed, "")
            if SPANISH_CHARACTERS.search(cleaned):
                problems.append(f"[conventions#1] {path.relative_to(root)}:{number} is not in English")
    return problems


# ------------------------------------------------------------------ configuration.md, resilience.md
def check_hardcoded_resilience(root: Path) -> list[str]:
    problems: list[str] = []
    for path in _text_files(root, ("src",), (".py",)):
        if path.name == "settings.py":
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if HARDCODED_TIMEOUT.search(line):
                problems.append(
                    f"[resilience#1] {path.relative_to(root)}:{number} hard-codes a timeout; read it from settings"
                )
    return problems


def _settings_fields(root: Path) -> list[str]:
    tree = ast.parse((root / "src" / "core" / "settings.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == "Settings":
            return [n.target.id for n in node.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)]
    return []


def check_env_example(root: Path) -> list[str]:
    example = (root / ".env.example").read_text(encoding="utf-8")
    return [
        f"[configuration#3] .env.example does not list APP_{field.upper()}"
        for field in _settings_fields(root)
        if f"APP_{field.upper()}" not in example
    ]


# ------------------------------------------------------------------ testing.md
def check_test_markers(root: Path) -> list[str]:
    problems: list[str] = []
    for level in ("integration", "e2e"):
        for path in sorted((root / "tests" / level).rglob("test_*.py")):
            if f"pytest.mark.{level}" not in path.read_text(encoding="utf-8"):
                problems.append(f"[testing#6] {path.relative_to(root)} must be marked with pytest.mark.{level}")
    return problems


# ------------------------------------------------------------------ sdd.md, architecture.md
def check_domains_are_specified_and_registered(root: Path) -> list[str]:
    problems: list[str] = []
    designed = {d.name for d in _design_domains(root)}
    coded_root = root / "src" / "domains"
    coded = (
        {d.name for d in coded_root.iterdir() if d.is_dir() and d.name != "__pycache__"}
        if coded_root.is_dir()
        else set()
    )
    main_text = (root / "src" / "main.py").read_text(encoding="utf-8")
    problems.extend(
        f"[sdd#1] src/domains/{name} has no design spec in specs/design/{name}/" for name in sorted(coded - designed)
    )
    problems.extend(
        f"[sdd#6] domain '{name}' is specified but src/domains/{name} does not exist"
        for name in sorted(designed - coded)
    )
    problems.extend(
        f"[architecture#domains] domain '{name}' is not registered in DOMAINS (src/main.py)"
        for name in sorted(designed)
        if f'name="{name}"' not in main_text
    )
    return problems


# ------------------------------------------------------------------ security-coding.md#10, configuration.md#8
PLACEHOLDER_VALUE = re.compile(r"^(__[A-Z0-9_]+__)?$")
SECRET_KEY_NAME = re.compile(r"password|passwd|pwd|token|secret|api_?key|credential", re.IGNORECASE)


def _manifest_problems(root: Path, path: Path) -> list[str]:
    relative = path.relative_to(root)
    problems: list[str] = []
    for doc in yaml.safe_load_all(path.read_text(encoding="utf-8")):
        if not isinstance(doc, dict):
            continue
        kind = doc.get("kind")
        if kind == "Secret" and path.name == "application.yaml":
            problems.append(f"[security-coding#10] {relative}: repository credentials must not be committed")
        values = {**(doc.get("stringData") or {}), **(doc.get("data") or {})} if kind == "Secret" else {}
        if kind == "ConfigMap":
            values = {k: v for k, v in (doc.get("data") or {}).items() if SECRET_KEY_NAME.search(str(k))}
        rule = "security-coding#10" if kind == "Secret" else "configuration#8"
        problems.extend(
            f"[{rule}] {relative}: value of '{key}' must be a __PLACEHOLDER__, not a real value"
            for key, value in values.items()
            if not PLACEHOLDER_VALUE.match(str(value))
        )
    return problems


def check_deployment_manifests(root: Path) -> list[str]:
    base = root / "deployment"
    manifests = sorted(base.rglob("*.yaml")) if base.is_dir() else []
    return [problem for path in manifests for problem in _manifest_problems(root, path)]


# ------------------------------------------------------------------ git.md, deployment.md: release and pipeline parity
CI_COMMANDS = ("ruff check", "ruff format --check", "mypy", "lint-imports", "check_design", "check_traceability")
CI_COMMANDS += ("check_rules", "pytest")
HOOK_COMMANDS = ("ruff", "mypy", "lint-imports", "check_design", "check_traceability", "check_rules")


def check_release_and_pipeline(root: Path) -> list[str]:
    problems: list[str] = []
    release = root / "release.ini"
    if not release.is_file() or not re.fullmatch(r"version:\d+\.\d+\.\d+", release.read_text(encoding="utf-8").strip()):
        problems.append("[git#9] release.ini must contain exactly 'version:X.Y.Z'")
    for filename, commands in ((".github/workflows/ci.yml", CI_COMMANDS), (".pre-commit-config.yaml", HOOK_COMMANDS)):
        path = root / filename
        text = path.read_text(encoding="utf-8") if path.is_file() else ""
        problems.extend(f"[enforcement] {filename} does not run '{c}'" for c in commands if c not in text)
    return problems


# ------------------------------------------------------------------ enforcement.md: the rules themselves
FRONTMATTER = re.compile(r'\A---\npaths:\n(?:  - "[^"\n]+"\n)+---\n')
NUMBERED_LINE = re.compile(r"^\s*(\d+)\.\s", re.MULTILINE)
ALWAYS_LOADED_BUDGET = 16_000  # bytes: CLAUDE.md plus every rule file without `paths`
RULE_FILE_MAX = 6_000  # bytes per rule file


def _numbering_gaps(body: str) -> list[str]:
    gaps, previous = [], 0
    for number in (int(n) for n in NUMBERED_LINE.findall(body)):
        if number != 1 and number != previous + 1:
            gaps.append(f"{previous} is followed by {number}")
        previous = number
    return gaps


def _rule_file_problems(path: Path, claude: str) -> tuple[list[str], int]:
    text = path.read_text(encoding="utf-8")
    name, problems = f".claude/rules/{path.name}", []
    always_loaded = 0
    if text.startswith("---"):
        if not FRONTMATTER.match(text):
            problems.append(f'[enforcement] {name}: frontmatter must be `paths:` followed by quoted globs ("- ...")')
        body = FRONTMATTER.sub("", text, count=1)
    else:
        body, always_loaded = text, len(text.encode())
    problems.extend(f"[enforcement] {name}: numbered rules are not contiguous ({g})" for g in _numbering_gaps(body))
    if len(text.encode()) > RULE_FILE_MAX:
        problems.append(f"[enforcement] {name} is larger than {RULE_FILE_MAX} bytes; split it")
    if f"`{path.stem}`" not in claude and f"`{path.name}`" not in claude:
        problems.append(f"[enforcement] {name} is not listed in the rule index of CLAUDE.md")
    return problems, always_loaded


def check_rule_files(root: Path) -> list[str]:
    claude_path = root / "CLAUDE.md"
    claude = claude_path.read_text(encoding="utf-8")
    problems: list[str] = []
    always_loaded = len(claude.encode())
    for path in sorted((root / ".claude" / "rules").glob("*.md")):
        file_problems, size = _rule_file_problems(path, claude)
        problems.extend(file_problems)
        always_loaded += size
    if always_loaded > ALWAYS_LOADED_BUDGET:
        problems.append(
            f"[enforcement] always-loaded context is {always_loaded} bytes (budget {ALWAYS_LOADED_BUDGET}): "
            "scope more rule files with `paths:` or shorten CLAUDE.md"
        )
    return problems


# ------------------------------------------------------------------ enforcement.md: project hooks
HOOK_SCRIPTS = ("code_graph_gate.py", "git_guard.py", "protect_paths.py", "format_edited_file.py")


def check_claude_hooks(root: Path) -> list[str]:
    settings = root / ".claude" / "settings.json"
    if not settings.is_file():
        return ["[enforcement] .claude/settings.json does not exist"]
    text = settings.read_text(encoding="utf-8")
    problems = [
        f"[enforcement] .claude/settings.json does not run scripts/hooks/{s}" for s in HOOK_SCRIPTS if s not in text
    ]
    problems.extend(
        f"[enforcement] scripts/hooks/{s} does not exist"
        for s in HOOK_SCRIPTS
        if not (root / "scripts" / "hooks" / s).is_file()
    )
    return problems


# ------------------------------------------------------------------ local-environment.md <-> docker-compose.yml
def _environment_module() -> Any:
    import importlib.util

    path = Path(__file__).with_name("design_environment.py")
    spec = importlib.util.spec_from_file_location("design_environment", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _spec_services(root: Path) -> dict[str, dict[str, Any]]:
    parse = _environment_module().parse_services
    services: dict[str, dict[str, Any]] = {}
    for domain in _design_domains(root):
        spec = domain / "local-environment.md"
        if spec.is_file():
            for name, service in parse(spec.read_text(encoding="utf-8")).items():
                services.setdefault(name, service)
    return services


def _compose_service_problems(name: str, spec: dict[str, Any], actual: dict[str, Any]) -> list[str]:
    where = f"[compose] service `{name}`"
    problems = []
    published = {str(p).split(":")[0] + ":" + str(p).split(":")[-1] for p in actual.get("ports", [])}
    problems.extend(f"{where} does not publish {p} from the spec" for p in spec["ports"] if p not in published)
    depends = actual.get("depends_on") or []
    depends = list(depends)  # a list of names or a mapping: iterating yields the names
    problems.extend(f"{where} does not depend on `{d}` as the spec says" for d in spec["depends"] if d not in depends)
    if "healthcheck" not in actual:
        problems.append(f"{where} has no healthcheck")
    if name == "app" and "build" not in actual:
        problems.append(f"{where} must be built from the Dockerfile (`build:`)")
    return problems


def check_compose(root: Path) -> list[str]:
    """`docker-compose.yml` must implement `local-environment.md` (services, ports, dependencies, healthchecks)."""
    spec_services = _spec_services(root)
    compose = root / "docker-compose.yml"
    if not spec_services:
        return []
    if not compose.is_file():
        return ["[compose] docker-compose.yml does not exist but a local-environment.md spec does"]
    actual = (yaml.safe_load(compose.read_text(encoding="utf-8")) or {}).get("services") or {}
    problems = [
        f"[compose] service `{n}` of the spec is missing in docker-compose.yml"
        for n in spec_services
        if n not in actual
    ]
    problems.extend(
        f"[compose] service `{n}` is not in any local-environment.md" for n in actual if n not in spec_services
    )
    for name, spec in spec_services.items():
        if name in actual:
            problems += _compose_service_problems(name, spec, actual[name])
    return problems


CHECKS: list[Callable[[Path], list[str]]] = [
    check_contracts,
    check_error_catalogs,
    check_naming,
    check_language,
    check_hardcoded_resilience,
    check_env_example,
    check_test_markers,
    check_domains_are_specified_and_registered,
    # `check_deployment_manifests` is not run: the team commits the values of its manifests in `deployment/`.
    check_release_and_pipeline,
    check_rule_files,
    check_claude_hooks,
    check_compose,
]


def _in_progress() -> ModuleType:
    """`scripts/in_progress.py`, loaded by path so the script works both as a command and imported by a test."""
    spec = importlib.util.spec_from_file_location("in_progress", Path(__file__).with_name("in_progress.py"))
    if spec is None or spec.loader is None:
        raise ImportError("scripts/in_progress.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check_rules_with_pending(root: Path) -> tuple[list[str], list[str]]:
    """(problems that fail, plus stale entries of the in-progress list; problems recorded as pending)."""
    in_progress = _in_progress()
    work = in_progress.load(root)
    blocking, pending = in_progress.split([problem for check in CHECKS for problem in check(root)], work)
    stale = [p for p in in_progress.stale(work, in_progress.collect_done(root)) if "REQ-" not in p]
    return blocking + stale, pending


def check_rules(root: Path) -> list[str]:
    """The problems that fail: every broken rule except the work recorded as pending in `in_progress.yaml`."""
    return check_rules_with_pending(root)[0]


def main() -> int:
    blocking, pending = check_rules_with_pending(ROOT)
    if _in_progress().report(blocking, pending, "Rules broken:"):
        return 1
    print("Rules OK.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
