# SDD Methodology

## Artifact chain

`specs/design/<domain>/` → `specs/implementation/<domain>/` → code + tests (`src/`, `tests/`) → verification (contract + traceability)

1. **Design spec** (`specs/design/<domain>/`): by people, **segmented by topic** (`README.md`, `requirements.md`, `model.md`, `security.md`, `data-sources.md`, `errors.md`, `dependencies.md`, `local-environment.md` (the docker compose stack to test the app), `openapi.yaml`). Immutable for the agent: if incomplete or contradictory, stop and ask.
2. **Implementation spec** (`specs/implementation/<domain>/`): agent-generated **for the implementing agent/model**; free layout. Only fixed file: `index.md` (order of work, how to read the rest). Default: small task files in `tasks/`; see `specs/implementation/_template/README.md`.
3. **Code and tests**: derived only from the implementation spec.
4. **Verification**: code meets OpenAPI contract; every requirement has at least one test.

## Requirements with IDs

Each design requirement has unique ID `REQ-<DOM>-NNN` (e.g. `REQ-STA-001`).

- Implementation spec covers **all** IDs and **all** contract `operationId`s.
- Each test covering a requirement declares `@pytest.mark.req("REQ-STA-001")`.
- `scripts/check_traceability.py` fails if `implementation/<domain>/index.md` missing, a design ID or `operationId` absent from the implementation folder, or a design ID has no test.
- ID without test = unmet requirement.

## Process rules

1. No `src/` code without implementation spec for the domain.
2. Design spec changes: regenerate and re-verify implementation spec; never patch code without updating specs.
3. Endpoints come from design `openapi.yaml`; no adding/removing routes, parameters or `operationId` (see `openapi.md`).
4. Done only when all pass: lint, types, `import-linter`, unit + integration + e2e tests, contract conformance, traceability, `check_rules.py` (see `enforcement.md`).
5. Record non-obvious decisions with `manage_adr`.
6. Repository holds **one or several domains**; each has folders in `specs/design/` and `specs/implementation/`, registered in `DOMAINS` (`src/main.py`).
7. `hello` domain is a reference; remove (`scripts/remove_demo.py`) before real domains.
