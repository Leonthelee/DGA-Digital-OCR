"""Nothing the inputs say may be silently lost: the coverage checks must catch every kind of loss."""

import importlib.util
from pathlib import Path

import pytest
import yaml

from tests.unit.scripts.design_sample import FILES

REPO = Path(__file__).resolve().parents[3]


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


check_design = _load("check_design")
coverage = _load("design_coverage")

SPEC = """# Territory

Intro that is not a section of its own.

## 1 Purpose
Why the domain exists.

## 2 Basins
### 2.1 Rules
A basin has one valid code.
### 2.2 Fields
Name and code.
### 2.3 Limits
At most 50 per page.

## 3 Security
Who may read.
"""

HEADER = "# Coverage\n\n| Item | Source | Kind | Disposition | Where | Reason |\n|---|---|---|---|---|---|\n"
GOOD_ROWS = [
    "| Purpose | spec.md §1 | other | covered | `README.md` | |",
    "| Basin rules | spec.md §2.1–2.3 | rule | covered | `REQ-HEL-001` | |",
    "| Security | spec.md §3 | scope | covered | `security.md` | |",
]


def _build(tmp_path: Path, rows: list[str] | None = None, status: str = "Draft") -> Path:
    """A valid design spec built from `inputs/spec.md`, with a ledger."""
    domain = tmp_path / "specs" / "design" / "hello"
    domain.mkdir(parents=True)
    for name, text in FILES.items():
        (domain / name).write_text(text, encoding="utf-8")
    readme = (domain / "README.md").read_text(encoding="utf-8").replace("Reference. Not a real domain.", status)
    readme = readme.replace("## Status", "## Sources\n- `inputs/spec.md`: the original specification\n\n## Status")
    (domain / "README.md").write_text(readme, encoding="utf-8")
    requirements = (domain / "requirements.md").read_text(encoding="utf-8")
    requirements = requirements.replace("| Priority |", "| Priority | Source |").replace(
        "|---|---|---|---|", "|---|---|---|---|---|"
    )
    requirements = "\n".join(
        f"{ln} spec.md §2.1 |" if ln.startswith("| REQ-") else ln for ln in requirements.splitlines()
    )
    (domain / "requirements.md").write_text(requirements + "\n", encoding="utf-8")
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    (inputs / "spec.md").write_text(SPEC, encoding="utf-8")
    (domain / "coverage.md").write_text(
        HEADER + "\n".join(GOOD_ROWS if rows is None else rows) + "\n", encoding="utf-8"
    )
    return domain


def _problems(domain: Path) -> str:
    return "\n".join(check_design.check_domain(domain))


# ------------------------------------------------------------------ markdown inputs and the ledger
def test_a_complete_ledger_passes(tmp_path):
    assert check_design.check_domain(_build(tmp_path)) == []


def test_every_section_of_a_markdown_input_must_be_cited(tmp_path):
    domain = _build(tmp_path, GOOD_ROWS[:1] + GOOD_ROWS[2:])  # §2.1–2.3 never cited

    messages = _problems(domain)

    assert "section '2.1 Rules' is not cited" in messages
    assert "section '2.3 Limits' is not cited" in messages
    assert "section '1 Purpose'" not in messages


def test_a_range_cites_only_its_own_sibling_sections(tmp_path):
    rows = [GOOD_ROWS[0], "| Rules | spec.md §2.1–2.2 | rule | covered | `REQ-HEL-001` | |", GOOD_ROWS[2]]

    messages = _problems(_build(tmp_path, rows))

    assert "section '2.3 Limits' is not cited" in messages
    assert "section '2.1 Rules'" not in messages


def test_a_section_can_be_cited_by_its_title(tmp_path):
    rows = [GOOD_ROWS[0], GOOD_ROWS[1], "| Security | spec.md Security | scope | covered | `security.md` | |"]

    assert check_design.check_domain(_build(tmp_path, rows)) == []


def test_a_section_number_is_not_matched_by_a_longer_one(tmp_path):
    rows = [GOOD_ROWS[0], "| Rules | spec.md §2.10 | rule | covered | `REQ-HEL-001` | |", GOOD_ROWS[2]]

    assert "section '2.1 Rules' is not cited" in _problems(_build(tmp_path, rows))


def test_a_missing_ledger_is_reported(tmp_path):
    domain = _build(tmp_path)
    (domain / "coverage.md").unlink()

    assert "coverage.md is missing" in _problems(domain)


def test_a_source_that_no_row_cites_is_reported(tmp_path):
    assert "source `inputs/spec.md` is not cited by any row" in _problems(
        _build(tmp_path, ["| x | other.md §1 | rule | open | | why |"])
    )


def test_covered_must_point_to_something_that_exists(tmp_path):
    rows = [GOOD_ROWS[0], "| Rules | spec.md §2.1–2.3 | rule | covered | `REQ-HEL-099` | |", GOOD_ROWS[2]]

    assert "'covered' must name" in _problems(_build(tmp_path, rows))


def test_an_exclusion_needs_the_owners_decision(tmp_path):
    rows = [GOOD_ROWS[0], "| Rules | spec.md §2.1–2.3 | rule | excluded | | not needed |", GOOD_ROWS[2]]
    assert "cite `interview` in Reason" in _problems(_build(tmp_path, rows))

    rows[1] = "| Rules | spec.md §2.1–2.3 | rule | excluded | | interview: out of scope for v1 |"
    assert check_design.check_domain(_build(tmp_path / "second", rows)) == []


def test_an_open_item_needs_a_reason_and_blocks_approval(tmp_path):
    rows = [GOOD_ROWS[0], "| Rules | spec.md §2.1–2.3 | rule | open | | Which region applies? |", GOOD_ROWS[2]]

    assert check_design.check_domain(_build(tmp_path, rows)) == []
    messages = _problems(_build(tmp_path / "approved", rows, status="Approved"))
    assert "an approved spec cannot have 'open' items" in messages


def test_a_section_of_another_domain_can_be_sent_elsewhere(tmp_path):
    rows = [GOOD_ROWS[0], "| Basin rules | spec.md §2.1–2.3 | rule | elsewhere | `territory` | |", GOOD_ROWS[2]]

    assert check_design.check_domain(_build(tmp_path, rows)) == []


def test_elsewhere_must_name_the_domain(tmp_path):
    rows = [GOOD_ROWS[0], "| Basin rules | spec.md §2.1–2.3 | rule | elsewhere | | |", GOOD_ROWS[2]]

    assert "'elsewhere' must name" in _problems(_build(tmp_path, rows))


def test_kind_and_disposition_must_be_known(tmp_path):
    rows = [GOOD_ROWS[0], "| Rules | spec.md §2.1–2.3 | magic | done | `REQ-HEL-001` | |", GOOD_ROWS[2]]

    messages = _problems(_build(tmp_path, rows))

    assert "Kind must be one of" in messages or "Disposition must be one of" in messages


def test_code_blocks_are_not_read_as_sections(tmp_path):
    domain = _build(tmp_path)
    (tmp_path / "inputs" / "spec.md").write_text(SPEC + "\n```bash\n# a shell comment\nls\n```\n", encoding="utf-8")

    assert check_design.check_domain(domain) == []


# ------------------------------------------------------------------ OpenAPI inputs
CONTRACT = {
    "openapi": "3.1.0",
    "info": {"title": "T", "version": "1"},
    "servers": [{"url": "https://api.example.org/hello/v1"}, {"url": "http://localhost:8000/hello/v1"}],
    "paths": {
        "/greetings/{name}": {
            "get": {
                "operationId": "getGreeting",
                "security": [{"bearerAuth": ["hello.greetings:read"]}],
                "parameters": [
                    {"name": "name", "in": "path", "required": True, "schema": {"type": "string"}},
                    {"name": "lang", "in": "query", "schema": {"type": "string"}},
                ],
                "responses": {
                    "200": {
                        "description": "ok",
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Greeting"}}},
                    },
                    "404": {"description": "missing"},
                },
            }
        }
    },
    "components": {
        "schemas": {
            "Greeting": {
                "type": "object",
                "required": ["message", "language"],
                "properties": {"message": {"type": "string"}, "language": {"type": "string"}},
            }
        }
    },
}


def _with_contract_input(tmp_path: Path, source: dict, kept: dict) -> tuple[Path, Path]:
    inputs = tmp_path / "inputs"
    inputs.mkdir(parents=True)
    (inputs / "swagger.yaml").write_text(yaml.safe_dump(source), encoding="utf-8")
    domain = tmp_path / "specs" / "design" / "hello"
    domain.mkdir(parents=True)
    (domain / "openapi.yaml").write_text(yaml.safe_dump(kept), encoding="utf-8")
    return inputs / "swagger.yaml", domain / "openapi.yaml"


def _changed(mutate) -> dict:
    kept = yaml.safe_load(yaml.safe_dump(CONTRACT))
    kept["servers"] = [{"url": "/hello/v1"}]  # the one allowed difference
    mutate(kept)
    return kept


def _op(doc: dict) -> dict:
    return doc["paths"]["/greetings/{name}"]["get"]


def _diff(tmp_path: Path, mutate=lambda d: None) -> list[str]:
    source, kept = _with_contract_input(tmp_path, CONTRACT, _changed(mutate))
    return coverage.compare_contracts(source, kept)


def test_a_contract_that_only_changes_servers_is_covered(tmp_path):
    assert _diff(tmp_path) == []


def test_extra_operations_in_the_output_are_allowed(tmp_path):
    def add(doc):
        doc["paths"]["/other"] = {"get": {"operationId": "getOther", "responses": {"200": {"description": "ok"}}}}

    assert _diff(tmp_path, add) == []


@pytest.mark.parametrize(
    "mutate,expected",
    [
        (lambda d: d["paths"].clear(), "is in the input but not in openapi.yaml"),
        (lambda d: _op(d).update(operationId="getHello"), "operationId changed"),
        (lambda d: _op(d)["parameters"].pop(), "parameters lost or changed"),
        (lambda d: _op(d)["parameters"][1].update(required=True), "parameters lost or changed"),
        (lambda d: _op(d)["responses"].pop("404"), "response codes lost"),
        (lambda d: _op(d).update(security=[{"bearerAuth": ["hello.greetings:write"]}]), "security scopes lost"),
        (lambda d: d["components"]["schemas"]["Greeting"]["properties"].pop("language"), "response 200 shape differs"),
        (lambda d: d["components"]["schemas"]["Greeting"].update(required=["message"]), "response 200 shape differs"),
    ],
)
def test_anything_lost_from_the_input_contract_is_reported(tmp_path, mutate, expected):
    assert expected in "\n".join(_diff(tmp_path, mutate))


def test_adding_scopes_the_input_did_not_have_is_allowed(tmp_path):
    source = yaml.safe_load(yaml.safe_dump(CONTRACT))
    _op(source).pop("security")
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    (inputs / "swagger.yaml").write_text(yaml.safe_dump(source), encoding="utf-8")
    kept = tmp_path / "specs" / "design" / "hello"
    kept.mkdir(parents=True)
    (kept / "openapi.yaml").write_text(yaml.safe_dump(_changed(lambda d: None)), encoding="utf-8")

    assert coverage.compare_contracts(inputs / "swagger.yaml", kept / "openapi.yaml") == []


def test_shared_files_referenced_by_the_input_are_followed(tmp_path):
    shared = {"schemas": {"Greeting": CONTRACT["components"]["schemas"]["Greeting"]}}
    (tmp_path / "shared").mkdir()
    (tmp_path / "shared" / "common.yaml").write_text(yaml.safe_dump(shared), encoding="utf-8")
    source_doc = yaml.safe_load(yaml.safe_dump(CONTRACT))
    source_doc["paths"]["/greetings/{name}"]["get"]["responses"]["200"]["content"]["application/json"]["schema"] = {
        "$ref": "../shared/common.yaml#/schemas/Greeting"
    }
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    (inputs / "swagger.yaml").write_text(yaml.safe_dump(source_doc), encoding="utf-8")
    kept = tmp_path / "specs" / "design" / "hello"
    kept.mkdir(parents=True)
    kept_doc = _changed(lambda d: None)
    (kept / "openapi.yaml").write_text(yaml.safe_dump(kept_doc), encoding="utf-8")

    assert coverage.compare_contracts(inputs / "swagger.yaml", kept / "openapi.yaml") == []


def _list_swagger_as_a_source(tmp_path: Path, swagger: dict) -> Path:
    domain = _build(tmp_path)
    readme = (domain / "README.md").read_text(encoding="utf-8")
    readme = readme.replace("## Status", "- `inputs/swagger.yaml`: the published contract\n\n## Status", 1)
    (domain / "README.md").write_text(readme, encoding="utf-8")
    (tmp_path / "inputs" / "swagger.yaml").write_text(yaml.safe_dump(swagger), encoding="utf-8")
    return domain


def test_an_openapi_input_covered_by_openapi_yaml_passes_check_design(tmp_path):
    # The domain's openapi.yaml is the hello contract, which keeps everything CONTRACT says and adds more.
    domain = _list_swagger_as_a_source(tmp_path, CONTRACT)

    assert check_design.check_domain(domain) == []


def test_an_openapi_input_with_something_missing_fails_check_design(tmp_path):
    swagger = yaml.safe_load(yaml.safe_dump(CONTRACT))
    swagger["paths"]["/unknown"] = {"get": {"operationId": "getUnknown", "responses": {"200": {"description": "ok"}}}}
    domain = _list_swagger_as_a_source(tmp_path, swagger)

    assert "swagger.yaml: GET /unknown is in the input but not in openapi.yaml" in _problems(domain)


def test_a_swagger_two_input_is_compared_by_operations_and_parameters(tmp_path):
    old = {
        "swagger": "2.0",
        "paths": {"/greetings/{name}": {"get": {"operationId": "getGreeting", "responses": {"200": {}, "410": {}}}}},
    }
    domain = _list_swagger_as_a_source(tmp_path, old)

    assert "response codes lost ['410']" in _problems(domain)
