"""Work that is specified and approved but not implemented yet (`specs/implementation/in_progress.yaml`).

A phase is delivered in several pull requests, but its designs are approved together. Without this list, every
check that compares the design with the code would stay red until the last task merged. The list is the explicit,
reviewed record of what is still missing:

- a problem that names a listed domain, requirement, error code or compose service is reported as **pending** (a
  warning), never hidden;
- every other problem still fails;
- an entry that is already done (its requirement has a test, its domain exists and is registered, its service is in
  `docker-compose.yml`, its error code has a test) **fails** as stale, so the list can only shrink and the pull
  request that finishes a piece of work must remove it.

The owner decided this on 2026-12-03 for phase C; delete the file when the list is empty.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

FILE = Path("specs") / "implementation" / "in_progress.yaml"
_KEYS = {"domains", "requirements", "error_codes", "compose_services"}


@dataclass(frozen=True)
class InProgress:
    domains: frozenset[str] = field(default_factory=frozenset)
    requirements: frozenset[str] = field(default_factory=frozenset)
    error_codes: frozenset[str] = field(default_factory=frozenset)
    compose_services: frozenset[str] = field(default_factory=frozenset)


def load(root: Path) -> InProgress:
    path = root / FILE
    if not path.is_file():
        return InProgress()
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    unknown = set(data) - _KEYS
    if unknown:
        raise ValueError(f"{FILE}: unknown keys {sorted(unknown)}")
    return InProgress(**{key: frozenset(data.get(key) or ()) for key in _KEYS})


# ---- which problems are pending -----------------------------------------------------------------------------------
_PENDING_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"^\[(?P<domain>[a-z]+)\] (?P<item>REQ-[A-Z]+-\d{3}) has no test covering it$"), "requirement"),
    (re.compile(r"^\[errors#11\] (?P<domain>[a-z]+): error code (?P<item>[A-Z]+-\d{3}-\d{3}) has no test$"), "code"),
    (re.compile(r"^\[sdd#6\] domain '(?P<domain>[a-z]+)' is specified but"), "domain"),
    (re.compile(r"^\[architecture#domains\] domain '(?P<domain>[a-z]+)' is not registered"), "domain"),
    (re.compile(r"^\[compose\] service `(?P<item>[a-z]+)` of the spec is missing"), "service"),
    (re.compile(r"^\[compose\] service `app` does not depend on `(?P<item>[a-z]+)`"), "service"),
]


def is_pending(problem: str, work: InProgress) -> bool:
    for pattern, kind in _PENDING_PATTERNS:
        match = pattern.match(problem)
        if match is None:
            continue
        groups = match.groupdict()
        if groups.get("domain") in work.domains:
            return True
        item = groups.get("item")
        return {
            "requirement": item in work.requirements,
            "code": item in work.error_codes,
            "service": item in work.compose_services,
            "domain": False,
        }[kind]
    return False


def split(problems: list[str], work: InProgress) -> tuple[list[str], list[str]]:
    """(blocking problems, pending problems)."""
    pending = [problem for problem in problems if is_pending(problem, work)]
    return [problem for problem in problems if problem not in pending], pending


@dataclass(frozen=True)
class Done:
    """What the repository already has, to find entries of the list that are finished."""

    tests_text: str
    coded_domains: frozenset[str]
    registered_domains: frozenset[str]
    compose_services: frozenset[str]
    domain_requirements: dict[str, frozenset[str]]


def stale(work: InProgress, done: Done) -> list[str]:
    """Entries already finished: the pull request that finished each one must remove it from the list."""
    where = f"[in-progress] {FILE.as_posix()}:"
    tested = [*sorted(work.requirements), *sorted(work.error_codes)]
    problems = [f"{where} {item} already has a test; remove it" for item in tested if item in done.tests_text]
    problems += [
        f"{where} service `{name}` is in docker-compose.yml; remove it"
        for name in sorted(work.compose_services & done.compose_services)
    ]
    for domain in sorted(work.domains):
        requirements = done.domain_requirements.get(domain, frozenset())
        finished = domain in done.coded_domains and domain in done.registered_domains
        if finished and requirements and all(req in done.tests_text for req in requirements):
            problems.append(f"{where} domain '{domain}' is implemented, registered and tested; remove it")
    return problems


_REQ = re.compile(r"\bREQ-[A-Z]+-\d{3}\b")


def collect_done(root: Path) -> Done:
    tests_text = "\n".join(p.read_text(encoding="utf-8") for p in (root / "tests").rglob("*.py"))
    domains_root = root / "src" / "domains"
    coded = {d.name for d in domains_root.iterdir() if d.is_dir()} if domains_root.is_dir() else set()
    main = root / "src" / "main.py"
    main_text = main.read_text(encoding="utf-8") if main.is_file() else ""
    registered = {name for name in coded if f'name="{name}"' in main_text}
    compose = root / "docker-compose.yml"
    services = set(
        ((yaml.safe_load(compose.read_text(encoding="utf-8")) or {}).get("services") or {}) if compose.is_file() else {}
    )
    design_root = root / "specs" / "design"
    requirements = (
        {
            design.name: frozenset(_REQ.findall("\n".join(p.read_text(encoding="utf-8") for p in design.glob("*.md"))))
            for design in design_root.iterdir()
            if design.is_dir() and not design.name.startswith("_")
        }
        if design_root.is_dir()
        else {}
    )
    return Done(tests_text, frozenset(coded), frozenset(registered), frozenset(services), requirements)


def report(blocking: list[str], pending: list[str], title: str) -> int:
    """Prints both lists; the exit code depends only on the blocking problems."""
    if pending:
        print(f"Pending, recorded in {FILE.as_posix()} (not failing):")
        print("\n".join(f"  - {p}" for p in pending))
    if blocking:
        print(title)
        print("\n".join(f"  - {p}" for p in blocking))
        return 1
    return 0
