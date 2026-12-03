"""Tests for scripts/design_environment.py (the local-environment.md checker)."""

import importlib.util
from pathlib import Path

import pytest

from tests.unit.scripts.design_sample import FILES

_PATH = Path(__file__).resolve().parents[3] / "scripts" / "design_environment.py"
_spec = importlib.util.spec_from_file_location("design_environment", _PATH)
assert _spec is not None and _spec.loader is not None
env = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(env)

SPEC = FILES["local-environment.md"]
SOURCES = FILES["data-sources.md"]


def _check(text: str = SPEC, sources: str = SOURCES) -> str:
    return "\n".join(env.check_environment("hello", text, sources))


def test_the_sample_is_valid():
    assert _check() == ""


@pytest.mark.parametrize("section", ["Services", "Environment", "Seed data", "Authentication", "How to run"])
def test_a_missing_section_is_reported(section):
    text = SPEC.replace(f"## {section}", "## Other")
    assert f"section '## {section}' is missing" in _check(text)


def test_the_app_service_is_required():
    assert "must list the `app` service" in _check(SPEC.replace("| `app` |", "| `web` |"))


def test_app_must_publish_container_port_80():
    assert "container port 80" in _check(SPEC.replace("`8000:80`", "`8000:8080`"))


def test_ports_must_have_host_and_container():
    assert "must look like host:container" in _check(SPEC.replace("`8000:80`", "`80`"))


def test_a_dependency_must_be_listed():
    assert "depends on `mongo`, which is not listed" in _check(SPEC.replace("| none |", "| `mongo` |", 1))


def test_circular_dependencies_are_rejected():
    extra = "| `db` | `mongo:7` | Store | Greeting templates | `27017:27017` | `app` | `mongosh ping` |\n"
    text = SPEC.replace(
        "| `app` | `build` | The service under test | Greeting templates | `8000:80` | none |",
        "| `app` | `build` | The service under test | x | `8000:80` | `db` |",
    )
    text = text.replace("\n## Not emulated", extra + "\n## Not emulated", 1)
    assert "circular dependency" in _check(text)


def test_host_ports_must_be_unique():
    extra = "| `db` | `mongo:7` | Store | Greeting templates | `8000:27017` | none | `mongosh ping` |\n"
    assert "host port 8000 is used by more than one service" in _check(
        SPEC.replace("\n## Not emulated", extra + "\n## Not emulated", 1)
    )


def test_every_data_source_must_be_covered_or_not_emulated():
    sources = SOURCES + "| Case store | MongoDB | Cases | |\n"
    assert "'Case store' is neither emulated" in _check(sources=sources)


def test_a_data_source_listed_as_not_emulated_is_accepted():
    sources = SOURCES + "| Case store | MongoDB | Cases | |\n"
    text = SPEC.replace("## Not emulated\nNone", "## Not emulated\n- Case store: no local image; tests use a fake")
    assert _check(text, sources) == ""


def test_environment_variables_must_start_with_app():
    assert "must start with APP_" in _check(SPEC.replace("`APP_ENVIRONMENT`", "`ENVIRONMENT`"))


def test_how_to_run_needs_a_compose_command():
    assert "fenced block with `docker compose up`" in _check(SPEC.replace("docker compose up -d --wait", "make run"))
