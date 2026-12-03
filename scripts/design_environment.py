"""Validates `local-environment.md`: the design spec of the `docker compose` stack to run and test the app.

Used by `check_design.py`. The implementation creates `docker-compose.yml` from this file, and `check_rules.py` verifies
that the compose file and the spec agree (services, host ports, dependencies, healthchecks).

What it requires of the spec:
- sections: Services, Environment, Seed data, Authentication, How to run;
- a `app` service (the service under test) that listens on container port 80;
- every service has an image (or `build`), valid ports, a healthcheck, and depends only on listed services (no cycles);
- host ports are unique;
- every data source of `data-sources.md` (except `in memory` ones) is either emulated by a service (Covers column)
  or listed under `## Not emulated` with the reason;
- environment variables of the app start with `APP_`;
- the How to run section has a fenced block with `docker compose up`.
"""

import re

SECTIONS = ("Services", "Environment", "Seed data", "Authentication", "How to run")
PORT = re.compile(r"^\d{2,5}:\d{2,5}$")
BACKTICKED = re.compile(r"`([^`]+)`")
NONE_VALUES = {"", "none", "none.", "n/a"}


def _section(text: str, heading: str) -> str:
    match = re.search(
        rf"^##\s+{re.escape(heading)}\s*$(.*?)(?=^##\s|\Z)", text, re.MULTILINE | re.DOTALL | re.IGNORECASE
    )
    return match.group(1).strip() if match else ""


def _rows(text: str) -> list[list[str]]:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip().startswith("|")]
    rows = [[c.strip() for c in ln.strip("|").split("|")] for ln in lines]
    is_separator = [all(re.fullmatch(r":?-{2,}:?", c) for c in row) for row in rows]
    return [
        row
        for index, row in enumerate(rows)
        if not is_separator[index] and not (index + 1 < len(rows) and is_separator[index + 1])
    ]


def _names(cell: str) -> list[str]:
    return BACKTICKED.findall(cell)


def parse_services(text: str) -> dict[str, dict[str, object]]:
    """Service name -> {image, role, covers, ports, depends, healthcheck} from the Services table."""
    services: dict[str, dict[str, object]] = {}
    for row in _rows(_section(text, "Services")):
        if len(row) < 7 or not _names(row[0]):
            continue
        name = _names(row[0])[0]
        services[name] = {
            "image": row[1],
            "role": row[2],
            "covers": row[3],
            "ports": [p.strip() for p in row[4].replace("`", "").split(",") if p.strip().lower() not in NONE_VALUES],
            "depends": _names(row[5]),
            "healthcheck": row[6],
        }
    return services


def _check_service(domain: str, name: str, service: dict[str, object]) -> list[str]:
    where = f"[{domain}/local-environment.md] service `{name}`"
    problems = []
    if not service["image"]:
        problems.append(f"{where}: Image is empty (an image tag, or `build`)")
    if not service["healthcheck"]:
        problems.append(f"{where}: Healthcheck is empty")
    for port in service["ports"]:  # type: ignore[attr-defined]
        if not PORT.match(str(port)):
            problems.append(f"{where}: port '{port}' must look like host:container")
    return problems


def _has_cycle(graph: dict[str, list[str]]) -> bool:
    visiting: set[str] = set()
    done: set[str] = set()

    def visit(node: str) -> bool:
        if node in done:
            return False
        if node in visiting:
            return True
        visiting.add(node)
        cyclic = any(visit(child) for child in graph.get(node, []))
        visiting.discard(node)
        done.add(node)
        return cyclic

    return any(visit(node) for node in graph)


def _check_graph(domain: str, services: dict[str, dict[str, object]]) -> list[str]:
    where = f"[{domain}/local-environment.md]"
    problems = []
    graph = {name: list(service["depends"]) for name, service in services.items()}  # type: ignore[call-overload]
    for name, depends in graph.items():
        problems.extend(
            f"{where} service `{name}` depends on `{d}`, which is not listed" for d in depends if d not in graph
        )
    if _has_cycle(graph):
        problems.append(f"{where} the services have a circular dependency")
    host_ports = [str(p).split(":")[0] for s in services.values() for p in s["ports"]]  # type: ignore[attr-defined]
    problems.extend(
        f"{where} host port {p} is used by more than one service"
        for p in sorted({p for p in host_ports if host_ports.count(p) > 1})
    )
    return problems


def _check_app(domain: str, services: dict[str, dict[str, object]]) -> list[str]:
    app = services.get("app")
    if app is None:
        return [f"[{domain}/local-environment.md] the Services table must list the `app` service under test"]
    if not any(str(p).endswith(":80") for p in app["ports"]):  # type: ignore[attr-defined]
        return [f"[{domain}/local-environment.md] `app` must publish container port 80 (host:80)"]
    return []


def _data_source_names(data_sources: str) -> list[tuple[str, str]]:
    return [(row[0], row[1].lower()) for row in _rows(data_sources) if len(row) >= 2 and row[0]]


def _check_coverage(domain: str, text: str, services: dict[str, dict[str, object]], data_sources: str) -> list[str]:
    covers = " ".join(str(s["covers"]).lower() for s in services.values())
    not_emulated = _section(text, "Not emulated").lower()
    problems = []
    for name, technology in _data_source_names(data_sources):
        if "in memory" in technology:
            continue
        if name.lower() not in covers and name.lower() not in not_emulated:
            problems.append(
                f"[{domain}/local-environment.md] data source '{name}' is neither emulated (Covers column) "
                "nor listed under '## Not emulated'"
            )
    return problems


def _check_sections(domain: str, text: str) -> list[str]:
    problems = [
        f"[{domain}/local-environment.md] section '## {s}' is missing or empty"
        for s in SECTIONS
        if not _section(text, s)
    ]
    run = _section(text, "How to run")
    if run and not re.search(r"```[^\n]*\n(?:.*\n)*?.*docker compose up", run):
        problems.append(f"[{domain}/local-environment.md] 'How to run' needs a fenced block with `docker compose up`")
    for row in _rows(_section(text, "Environment")):
        names = _names(row[0]) if row else []
        if names and not names[0].startswith("APP_"):
            problems.append(f"[{domain}/local-environment.md] environment variable `{names[0]}` must start with APP_")
    return problems


def check_environment(domain: str, text: str, data_sources: str) -> list[str]:
    services = parse_services(text)
    problems = _check_sections(domain, text)
    if not services:
        return [*problems, f"[{domain}/local-environment.md] the Services table lists no service"]
    for name, service in services.items():
        problems += _check_service(domain, name, service)
    return (
        problems
        + _check_graph(domain, services)
        + _check_app(domain, services)
        + _check_coverage(domain, text, services, data_sources)
    )
