---
name: sdd-verify
description: Verifies that the code of a domain (or of the whole API) complies with the design and implementation specs, the OpenAPI contract and the three test levels. Use after implementing or when the specs change.
---

# Verification against the specs

Run everything and report real results: do not declare "done" without the output of the commands.

## Checks (all must pass)
1. `uv run ruff check . && uv run ruff format --check .`
2. `uv run mypy src`
3. `uv run lint-imports`: layer contracts.
4. `uv run pytest tests/unit`
5. `uv run pytest tests/integration -m integration`: includes `test_openapi_contract.py` (contract conformance).
6. `uv run pytest tests/e2e -m e2e`
7. `uv run python scripts/check_traceability.py`: every design `REQ-*` is in the implementation spec and has at least one test.
7b. `uv run python scripts/check_rules.py`: contracts, error catalog, naming, language, settings and tests follow the project rules (see `.claude/rules/enforcement.md`).
7c. `docker compose config -q`, and when Docker is available: `docker compose up -d --wait`, the Smoke checks of `local-environment.md`, `uv run pytest tests/e2e -m e2e`, then `docker compose down -v`. Report "not run" (with the reason) if Docker is unavailable; never claim it passed.
8. Semantic review of the specs (agent, not only scripts):
   - Each requirement in the design spec is really covered by the code, not just referenced by a marker.
   - Each contract operation has a router, scopes, errors and 401/403 tests.
   - Swagger (`/<domain>/v1/docs`) shows the same endpoints, schemas and security as the contract.
   - There are no endpoints, parameters or fields outside the contract.

## If something fails
- Code that does not comply with the spec -> fix the code.
- Test that contradicts the spec -> fix the test.
- Ambiguous or contradictory spec -> stop and escalate; do not change the design spec on your own.
- Never disable or loosen a test to make it pass.

## Output
Table per check (passed/failed, evidence) and a list of `REQ-*` without coverage, if any.
