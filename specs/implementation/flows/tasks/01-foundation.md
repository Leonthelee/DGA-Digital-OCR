# Task 1: foundation

**Depends on:** none. **Requirements:** none directly; enables all.

## Goal
The project knows the `flows` domain: settings, `.env.example`, the model-store variable and the import contract of the base domain.

## Files
- `src/core/settings.py`: add `flows_ocr_flow_id: str = Field(default="ocrStandard", pattern=r"^[a-z][a-zA-Z0-9]{1,39}$")` and `model_dir: str = "/models"` (read-only store of weights and prompts). Do not remove `ocr_language` and `ocr_pdfa_level` yet (`ocr` task 10 does).
  Also `flows_node_grace_seconds: float = Field(default=5.0, gt=0)` (`APP_FLOWS_NODE_GRACE_SECONDS`): seconds the engine waits beyond a node's own `timeoutSeconds` (task 5). Timeouts are never literals in `src/` outside `settings.py` (`check_rules.py`, `HARDCODED_TIMEOUT`).
- `.env.example`: `APP_FLOWS_OCR_FLOW_ID=ocrStandard`, `APP_MODEL_DIR=/models` and `APP_FLOWS_NODE_GRACE_SECONDS=5` (`check_rules.py` fails when a setting is missing here).
- `.python-version`: the single line `3.13`, so `uv` builds the local `.venv` on the same Python as the image `python:3.13-slim-bookworm` (without it `uv` picks the newest installed interpreter, now 3.14). Recreate the environment (`uv sync`) after adding it; `requires-python = ">=3.12"` stays.
- `pyproject.toml`: add the import-linter contract

```toml
[[tool.importlinter.contracts]]
name = "flows is the base: it does not import the domains that run on it"
type = "forbidden"
source_modules = ["src.domains.flows"]
forbidden_modules = ["src.domains.ocr"]
```

  The first task of `vision` and of `extraction` appends their module to `forbidden_modules` and creates the independence contracts (import-linter fails on modules that do not exist yet, so each task lists only what exists).
- `src/domains/flows/__init__.py`, `src/domains/flows/services/__init__.py`, `src/repositories/flows/__init__.py`, `src/adapters/flows/__init__.py`, `src/adapters/flows/http/__init__.py`: empty package files, as the `ocr` packages.

## Tests
`tests/unit/test_settings_flows.py`: defaults (`ocrStandard`, `/models`, grace 5.0; grace 0 is refused); `.python-version` holds `3.13` (read the file); `APP_FLOWS_OCR_FLOW_ID=Bad-Id` is refused at startup. No `REQ` marker (infrastructure).

## Acceptance
`uv run pytest tests/unit/test_settings_flows.py -q && uv run lint-imports && uv run python scripts/check_rules.py` (expected: tests pass, contracts kept; `check_rules.py` may still report the domains not yet registered and the compose drift).
