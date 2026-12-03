"""The rules checker must fail on code that breaks a rule, not just pass on good code."""

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "check_rules.py"
spec = importlib.util.spec_from_file_location("check_rules", SCRIPT)
assert spec and spec.loader
check_rules = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_rules)

GOOD_CONTRACT = """
openapi: 3.1.0
info: {title: t, version: "1"}
servers: [{url: /demo/v1}]
paths:
  /stations/{code}/measurements:
    get:
      operationId: listMeasurements
      security: [{bearerAuth: []}]
      parameters:
        - {name: basin.code, in: query, schema: {type: string}}
      responses:
        "200": {description: ok}
        "401": {$ref: "#/components/responses/Problem"}
        "403": {$ref: "#/components/responses/Problem"}
components:
  responses:
    Problem:
      description: error
      content:
        application/problem+json: {schema: {type: object}}
"""


def _repo(tmp_path: Path, contract: str = GOOD_CONTRACT, errors: str | None = None) -> Path:
    design = tmp_path / "specs" / "design" / "demo"
    design.mkdir(parents=True)
    (design / "openapi.yaml").write_text(contract, encoding="utf-8")
    if errors is not None:
        (design / "errors.md").write_text(errors, encoding="utf-8")
    (tmp_path / "tests").mkdir()
    return tmp_path


def _messages(root: Path, check) -> str:
    return "\n".join(check(root))


def test_a_good_contract_passes(tmp_path):
    assert check_rules.check_contracts(_repo(tmp_path)) == []


@pytest.mark.parametrize(
    "bad_path,rule",
    [
        ("/station-measurements", "api-design#3"),  # hyphen
        ("/stationMeasurements", "api-design#3"),  # compound word, camelCase
        ("/station", "api-design#1"),  # singular
        ("/a/b/c/d", "api-design#4"),  # nested too deep
    ],
)
def test_bad_paths_are_rejected(tmp_path, bad_path, rule):
    contract = GOOD_CONTRACT.replace("/stations/{code}/measurements", bad_path)

    assert rule in _messages(_repo(tmp_path, contract), check_rules.check_contracts)


def _repo_with_shared_problem(tmp_path: Path, media_type: str) -> Path:
    """A contract whose error responses live in specs/design/_shared/canonical.yaml (an external $ref)."""
    contract = GOOD_CONTRACT.replace("#/components/responses/Problem", "../_shared/canonical.yaml#/responses/Problem")
    root = _repo(tmp_path, contract)
    shared = root / "specs" / "design" / "_shared"
    shared.mkdir()
    problem = f"responses:\n  Problem:\n    description: error\n    content:\n      {media_type}: {{schema: {{}}}}\n"
    (shared / "canonical.yaml").write_text(problem, encoding="utf-8")
    return root


def test_error_responses_in_a_shared_file_are_followed(tmp_path):
    root = _repo_with_shared_problem(tmp_path, "application/problem+json")

    assert check_rules.check_contracts(root) == []


def test_a_shared_error_response_that_is_not_problem_json_is_still_rejected(tmp_path):
    root = _repo_with_shared_problem(tmp_path, "application/json")

    assert "errors#6" in _messages(root, check_rules.check_contracts)


def test_folders_starting_with_an_underscore_are_not_domains(tmp_path):
    root = _repo(tmp_path)
    shared = root / "specs" / "design" / "_shared"
    shared.mkdir()
    (shared / "openapi.yaml").write_text("not: a contract\n", encoding="utf-8")

    assert check_rules.check_contracts(root) == []


@pytest.mark.parametrize("operation_id", ["upsertMeasurement", "publishReport", "resolveCase", "verifyDocument"])
def test_common_business_verbs_are_accepted(tmp_path, operation_id):
    contract = GOOD_CONTRACT.replace("listMeasurements", operation_id)

    assert check_rules.check_contracts(_repo(tmp_path, contract)) == []


def test_wrong_server_prefix_is_rejected(tmp_path):
    contract = GOOD_CONTRACT.replace("/demo/v1", "/demo-api/v1")

    assert "api-design#6" in _messages(_repo(tmp_path, contract), check_rules.check_contracts)


def test_secured_operation_must_document_401_and_403(tmp_path):
    contract = GOOD_CONTRACT.replace('        "403": {$ref: "#/components/responses/Problem"}\n', "")

    assert "api-design#15" in _messages(_repo(tmp_path, contract), check_rules.check_contracts)


def test_error_responses_must_be_problem_json(tmp_path):
    contract = GOOD_CONTRACT.replace("application/problem+json", "application/json")

    assert "errors#6" in _messages(_repo(tmp_path, contract), check_rules.check_contracts)


def test_query_parameters_must_be_single_words(tmp_path):
    contract = GOOD_CONTRACT.replace("basin.code", "basin-code")

    assert "api-design#8" in _messages(_repo(tmp_path, contract), check_rules.check_contracts)


def test_error_catalog_detects_status_mismatch_duplicates_and_missing_tests(tmp_path):
    catalog = "| DEM-404-001 | 404 | a |\n| DEM-404-001 | 404 | dup |\n| DEM-409-001 | 404 | wrong status |\n"
    root = _repo(tmp_path, errors=catalog)

    messages = _messages(root, check_rules.check_error_catalogs)

    assert "defined twice" in messages
    assert "says HTTP 409 but its row says 404" in messages
    assert "DEM-404-001 has no test" in messages


def test_error_catalog_passes_when_every_code_has_a_test(tmp_path):
    root = _repo(tmp_path, errors="| DEM-404-001 | 404 | a |\n")
    (root / "tests" / "test_x.py").write_text('assert code == "DEM-404-001"\n', encoding="utf-8")

    assert check_rules.check_error_catalogs(root) == []


def test_naming_rejects_hyphens_and_generic_modules(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "water-rights.py").write_text("", encoding="utf-8")
    (tmp_path / "src" / "utils.py").write_text("", encoding="utf-8")

    messages = _messages(tmp_path, check_rules.check_naming)

    assert "water-rights.py must be snake_case" in messages
    assert "generic module names are forbidden" in messages


def test_language_rejects_spanish_text(tmp_path):
    (tmp_path / "src").mkdir()
    # The accented letter is built with chr() so this file itself stays in English (it is scanned by the checker).
    spanish_comment = "# configuraci" + chr(0xF3) + "n\n"
    (tmp_path / "src" / "a.py").write_text(spanish_comment, encoding="utf-8")

    assert "conventions#1" in _messages(tmp_path, check_rules.check_language)


def test_hardcoded_timeouts_are_rejected_outside_settings(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "client.py").write_text("client = Client(timeout=5)\n", encoding="utf-8")

    assert "resilience#1" in _messages(tmp_path, check_rules.check_hardcoded_resilience)


def test_integration_and_e2e_tests_must_be_marked(tmp_path):
    for level in ("integration", "e2e"):
        (tmp_path / "tests" / level).mkdir(parents=True)
        (tmp_path / "tests" / level / "test_a.py").write_text("def test_a(): pass\n", encoding="utf-8")

    messages = _messages(tmp_path, check_rules.check_test_markers)

    assert "pytest.mark.integration" in messages and "pytest.mark.e2e" in messages


def _write(root: Path, relative: str, text: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


MANIFEST = "apiVersion: v1\nkind: Secret\nmetadata: {name: s}\nstringData:\n  APP_MONGO_URL: %s\n"


def test_placeholder_secrets_are_accepted(tmp_path):
    _write(tmp_path, "deployment/dev/secrets.yaml", MANIFEST % '"__SET_ME__"')

    assert check_rules.check_deployment_manifests(tmp_path) == []


def test_real_secret_values_are_rejected(tmp_path):
    _write(tmp_path, "deployment/dev/secrets.yaml", MANIFEST % '"mongodb://admin:hunter2@host/db"')

    assert "security-coding#10" in _messages(tmp_path, check_rules.check_deployment_manifests)


def test_argocd_repository_credentials_are_rejected(tmp_path):
    credential = "apiVersion: v1\nkind: Secret\nmetadata: {name: repo}\nstringData:\n  password: __X__\n"
    _write(tmp_path, "deployment/application.yaml", credential)

    assert "repository credentials must not be committed" in _messages(tmp_path, check_rules.check_deployment_manifests)


def test_secret_looking_keys_in_a_configmap_are_rejected(tmp_path):
    configmap = "apiVersion: v1\nkind: ConfigMap\nmetadata: {name: c}\ndata:\n  API_TOKEN: abc123\n  LOG_LEVEL: INFO\n"
    _write(tmp_path, "deployment/dev/configmap.yaml", configmap)

    messages = _messages(tmp_path, check_rules.check_deployment_manifests)

    assert "configuration#8" in messages and "LOG_LEVEL" not in messages


def test_release_ini_and_pipeline_must_match_the_standard(tmp_path):
    _write(tmp_path, "release.ini", "version: 1\n")

    messages = _messages(tmp_path, check_rules.check_release_and_pipeline)

    assert "release.ini must contain exactly 'version:X.Y.Z'" in messages
    assert ".github/workflows/ci.yml does not run 'check_rules'" in messages
    assert ".pre-commit-config.yaml does not run 'mypy'" in messages


def _rules_repo(tmp_path: Path, rule: str, claude: str | None = None) -> Path:
    _write(tmp_path, ".claude/rules/sample.md", rule)
    _write(tmp_path, "CLAUDE.md", claude if claude is not None else "Index: `sample`\n")
    return tmp_path


def test_a_well_formed_scoped_rule_passes(tmp_path):
    rule = '---\npaths:\n  - "src/**"\n---\n\n# Sample\n\n1. One.\n2. Two.\n'

    assert check_rules.check_rule_files(_rules_repo(tmp_path, rule)) == []


def test_frontmatter_must_use_paths_with_quoted_globs(tmp_path):
    rule = "---\nglobs: src/**\n---\n\n1. One.\n"

    assert "frontmatter must be `paths:`" in _messages(_rules_repo(tmp_path, rule), check_rules.check_rule_files)


def test_numbered_rules_must_stay_contiguous(tmp_path):
    rule = '---\npaths:\n  - "src/**"\n---\n1. One.\n2. Two.\n4. Four.\n'

    assert "2 is followed by 4" in _messages(_rules_repo(tmp_path, rule), check_rules.check_rule_files)


def test_a_list_may_restart_at_one(tmp_path):
    rule = '---\npaths:\n  - "src/**"\n---\n1. One.\n2. Two.\n\n## Other\n1. Again.\n'

    assert check_rules.check_rule_files(_rules_repo(tmp_path, rule)) == []


def test_every_rule_file_must_be_in_the_index(tmp_path):
    rule = '---\npaths:\n  - "src/**"\n---\n1. One.\n'

    assert "not listed in the rule index" in _messages(
        _rules_repo(tmp_path, rule, claude="No index\n"), check_rules.check_rule_files
    )


def test_the_always_loaded_context_has_a_budget(tmp_path):
    rule = "# Always loaded (no `paths`)\n" + "x" * 17_000

    assert "always-loaded context" in _messages(_rules_repo(tmp_path, rule), check_rules.check_rule_files)


def test_a_rule_file_cannot_grow_past_its_limit(tmp_path):
    rule = '---\npaths:\n  - "src/**"\n---\n' + "x" * 7_000

    assert "is larger than" in _messages(_rules_repo(tmp_path, rule), check_rules.check_rule_files)


def test_the_claude_settings_must_run_every_hook(tmp_path):
    _write(tmp_path, ".claude/settings.json", '{"hooks": {}}')

    messages = _messages(tmp_path, check_rules.check_claude_hooks)

    assert "does not run scripts/hooks/code_graph_gate.py" in messages
    assert "scripts/hooks/git_guard.py does not exist" in messages


def test_the_repository_itself_follows_its_rules():
    assert check_rules.check_rules(Path(__file__).resolve().parents[3]) == []


POST_200_CONTRACT = """
openapi: 3.1.0
info: {title: t, version: "1"}
servers: [{url: /DOMAIN/v1}]
paths:
  /uploads:
    post:
      operationId: OPERATION
      responses:
        "200": {description: ok}
"""


def _post_200_repo(tmp_path: Path, domain: str, operation_id: str) -> Path:
    design = tmp_path / "specs" / "design" / domain
    design.mkdir(parents=True)
    contract = POST_200_CONTRACT.replace("DOMAIN", domain).replace("OPERATION", operation_id)
    (design / "openapi.yaml").write_text(contract, encoding="utf-8")
    (tmp_path / "tests").mkdir()
    return tmp_path


def test_a_post_answering_200_is_reported(tmp_path):
    root = _post_200_repo(tmp_path, "demo", "createThing")

    assert "api-design#11" in _messages(root, check_rules.check_contracts)


def test_documents_create_upload_may_answer_200(tmp_path):
    root = _post_200_repo(tmp_path, "documents", "createUpload")

    assert "api-design#11" not in _messages(root, check_rules.check_contracts)


def test_the_exception_does_not_extend_to_other_operations_of_documents(tmp_path):
    root = _post_200_repo(tmp_path, "documents", "createOther")

    assert "api-design#11" in _messages(root, check_rules.check_contracts)


def test_documents_create_move_may_answer_200(tmp_path):
    root = _post_200_repo(tmp_path, "documents", "createMove")

    assert "api-design#11" not in _messages(root, check_rules.check_contracts)


def test_documents_create_download_may_answer_200(tmp_path):
    root = _post_200_repo(tmp_path, "documents", "createDownload")

    assert "api-design#11" not in _messages(root, check_rules.check_contracts)
