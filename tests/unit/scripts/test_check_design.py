"""The design checker must fail on incomplete or inconsistent specs, not just pass on a good one."""

import importlib.util
from pathlib import Path

import pytest

from tests.unit.scripts.design_sample import FILES

REPO = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("check_design", REPO / "scripts" / "check_design.py")
assert spec and spec.loader
check_design = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_design)


def _write_sample(root: Path, name: str = "hello") -> Path:
    target = root / "specs" / "design" / name
    target.mkdir(parents=True)
    for filename, text in FILES.items():
        (target / filename).write_text(text, encoding="utf-8")
    return target


@pytest.fixture
def domain(tmp_path) -> Path:
    """A complete valid design spec that each test can break in one specific way.

    It does not depend on the `hello` demo, so the tests keep working after `remove_demo.py` deletes it.
    """
    return _write_sample(tmp_path)


def _edit(domain: Path, name: str, old: str, new: str) -> None:
    path = domain / name
    text = path.read_text(encoding="utf-8")
    assert old in text, f"fixture drifted: '{old}' not found in {name}"
    path.write_text(text.replace(old, new), encoding="utf-8")


def _messages(domain: Path, require_approved: bool = False) -> str:
    return "\n".join(check_design.check_domain(domain, require_approved))


def test_a_complete_design_spec_is_valid(domain):
    assert check_design.check_domain(domain, require_approved=True) == []


def test_every_required_file_must_exist(domain):
    (domain / "errors.md").unlink()

    assert "errors.md is missing" in _messages(domain)


def test_unresolved_placeholders_are_rejected(domain):
    _edit(domain, "model.md", "## Rules", "## Rules\nTODO decide the units <unit>")

    messages = _messages(domain)

    assert "unresolved placeholder 'TODO'" in messages
    assert "unresolved placeholder '<unit>'" in messages


def test_placeholders_inside_code_spans_are_allowed(domain):
    _edit(domain, "model.md", "## Rules", "## Rules\nThe id looks like `REQ-<DOM>-NNN`.")

    assert check_design.check_domain(domain) == []


@pytest.mark.parametrize("status", ["Finished", "wip"])
def test_status_must_be_a_known_one(domain, status):
    _edit(domain, "README.md", "Reference. Not a real domain.", status)

    assert "Status must be one of" in _messages(domain)


def test_a_draft_cannot_be_built(domain):
    _edit(domain, "README.md", "Reference. Not a real domain.", "Draft")

    assert check_design.check_domain(domain, require_approved=False) == []
    assert "must be approved before building" in _messages(domain, require_approved=True)


def test_open_questions_block_approval(domain):
    _edit(domain, "README.md", "Reference. Not a real domain.", "Approved")
    _edit(domain, "dependencies.md", "## Open questions\nNone.", "## Open questions\nWhich region applies?")

    assert "open questions must be resolved" in _messages(domain)


def test_a_requirement_cannot_point_to_an_unknown_operation(domain):
    _edit(domain, "requirements.md", "| `getGreeting` | must |\n| REQ-HEL-002", "| `getHello` | must |\n| REQ-HEL-002")

    assert "operation `getHello` is not in openapi.yaml" in _messages(domain)


def test_every_operation_needs_a_requirement(domain):
    path = domain / "requirements.md"
    path.write_text(path.read_text(encoding="utf-8").replace("`getGreeting`", "all"), encoding="utf-8")

    assert "operation getGreeting is not covered by any requirement" in _messages(domain)


def test_requirement_ids_must_be_unique_and_valid(domain):
    _edit(domain, "requirements.md", "REQ-HEL-002", "REQ-HEL-001")

    assert "REQ-HEL-001 is defined twice" in _messages(domain)


def test_priority_must_be_known(domain):
    _edit(domain, "requirements.md", "| must |\n| REQ-HEL-002", "| urgent |\n| REQ-HEL-002")

    assert "priority must be one of" in _messages(domain)


def test_a_secured_operation_needs_a_security_row(domain):
    path = domain / "security.md"
    path.write_text("# Security: hello\n\n| Operation | Scope | Scope rule |\n|---|---|---|\n", encoding="utf-8")

    assert "secured operation `getGreeting` has no row" in _messages(domain)


def test_scopes_must_match_the_contract(domain):
    _edit(domain, "security.md", "hello.greetings:read", "hello.greetings:write")

    assert "scopes differ from openapi.yaml" in _messages(domain)


def test_scopes_must_have_the_domain_resource_action_shape(domain):
    _edit(domain, "security.md", "hello.greetings:read", "greetings")
    _edit(domain, "openapi.yaml", "hello.greetings:read", "greetings")

    assert "must look like <domain>.<resource>:<action>" in _messages(domain)


def test_every_business_error_status_of_the_contract_needs_a_catalog_code(domain):
    path = domain / "errors.md"
    path.write_text("# Errors\n\n| Code | HTTP | When |\n|---|---|---|\n| HEL-404-001 | 404 | x |\n", encoding="utf-8")

    messages = _messages(domain)

    assert "declares HTTP 422 but no error code has that status" in messages


def test_generic_statuses_need_no_domain_code(domain):
    path = domain / "errors.md"
    path.write_text("# Errors\n\n| Code | HTTP | When |\n|---|---|---|\n| HEL-422-001 | 422 | x |\n", encoding="utf-8")

    messages = _messages(domain)

    assert "declares HTTP 401" not in messages
    assert "declares HTTP 404" not in messages


def test_a_data_source_needs_a_known_technology(domain):
    _edit(domain, "data-sources.md", "In memory (demo)", "A shoebox")

    assert "technology must be one of" in _messages(domain)


def test_the_contract_must_be_served_under_the_domain_prefix(domain):
    _edit(domain, "openapi.yaml", "url: /hello/v1", "url: /greetings/v1")

    assert "servers[0].url must be '/hello/v1'" in _messages(domain)


def test_an_operation_needs_a_summary(domain):
    _edit(domain, "openapi.yaml", "      summary: Get a greeting\n", "")

    assert "getGreeting: missing summary" in _messages(domain)


INPUT_TEXT = "# Original\n\n## 4 Rules\nA rule.\n"
LEDGER = (
    "# Coverage\n\n| Item | Source | Kind | Disposition | Where | Reason |\n|---|---|---|---|---|---|\n"
    "| A rule | original.md §4 | rule | covered | `REQ-HEL-001` | |\n"
)


def _with_sources(domain: Path, input_name: str | None = "inputs/original.md") -> None:
    """List `input_name` under Sources, and create that file (and its coverage ledger) next to the specs."""
    readme = (domain / "README.md").read_text(encoding="utf-8")
    bullet = f"- `{input_name}`: the original specification\n" if input_name else "None\n"
    (domain / "README.md").write_text(readme.replace("## Status", f"## Sources\n{bullet}\n## Status"), encoding="utf-8")
    if input_name:
        target = domain.parents[2] / input_name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(INPUT_TEXT, encoding="utf-8")
        (domain / "coverage.md").write_text(LEDGER, encoding="utf-8")


def _cite(domain: Path, source: str) -> None:
    """Add a Source column to every requirement row."""
    path = domain / "requirements.md"
    lines = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("| REQ-"):
            line = f"{line} {source} |"
        elif line.startswith("| ID"):
            line = f"{line} Source |"
        elif line.startswith("|---"):
            line = f"{line}---|"
        lines.append(line)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_a_spec_built_from_inputs_must_cite_them_in_every_requirement(domain):
    _with_sources(domain)

    messages = _messages(domain)

    assert "REQ-HEL-001: the Source column must cite one of the Sources" in messages


def test_requirements_that_cite_a_listed_source_pass(domain):
    _with_sources(domain)
    _cite(domain, "original.md §4")

    assert check_design.check_domain(domain) == []


def test_a_requirement_cannot_cite_something_that_is_not_a_listed_source(domain):
    _with_sources(domain)
    _cite(domain, "somewhere-else.md §4")

    assert "must cite one of the Sources" in _messages(domain)


def test_a_listed_source_must_exist(domain):
    _with_sources(domain)
    (domain.parents[2] / "inputs" / "original.md").unlink()
    _cite(domain, "original.md §4")

    assert "source `inputs/original.md` does not exist" in _messages(domain)


def test_a_spec_written_from_scratch_does_not_need_a_source_column(domain):
    _with_sources(domain, input_name=None)

    assert check_design.check_domain(domain) == []


def test_folders_starting_with_an_underscore_are_not_domains(tmp_path):
    _write_sample(tmp_path)
    shared = tmp_path / "specs" / "design" / "_shared"
    shared.mkdir()
    (shared / "canonical.yaml").write_text("components: {}\n", encoding="utf-8")

    assert check_design.check_design(tmp_path) == []


def test_two_domains_cannot_share_a_requirement_prefix(tmp_path):
    for name in ("hello", "other"):
        _write_sample(tmp_path, name)

    problems = check_design.check_design(tmp_path)

    assert any("REQ prefix HEL is already used" in p for p in problems)
