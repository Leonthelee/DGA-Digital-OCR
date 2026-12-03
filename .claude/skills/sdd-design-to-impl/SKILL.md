---
name: sdd-design-to-impl
description: Generates the implementation spec (specs/implementation/<domain>/) from the segmented design spec and its OpenAPI contract, in the layout that best suits the agent and model that will implement it. Use before writing the code of a domain, or when the design spec changes.
---

# From design spec to implementation spec

## Inputs
- `specs/design/<domain>/` (segmented: `README.md`, `requirements.md`, `model.md`, `security.md`, `data-sources.md`, `errors.md`, `dependencies.md`, `local-environment.md`, `openapi.yaml`)
- `.claude/rules/*.md` (architecture, hexagonal-guide, openapi, testing, ...)
- `specs/implementation/_template/README.md` (principles) and the reference example `specs/implementation/hello/`
- The **implementer**: which agent or model will execute the spec (given by the caller; if unknown, assume a smaller model and prefer small tasks)

## Procedure
1. **Orient** with `codegraph_context` / `get_architecture` (existing code) and read every design file with `Read`.
2. **Validate the input.** First run `uv run python scripts/check_design.py --require-approved <domain>`; if it fails, stop and report. Then check semantically: Check that every contract operation has requirements, scopes, data sources and errors defined. If something is missing or contradictory, **stop and ask**: do not invent behavior. Record unresolved items as open questions in `index.md`.
3. **Break the work into components** following the hexagonal architecture (`.claude/rules/hexagonal-guide.md`): `domains/<domain>/`, `repositories/<domain>/`, `adapters/<domain>/http/`, plus any shared piece in `core/` or `infrastructure/`.
4. **Choose the layout for the implementer.** Follow the principles in `specs/implementation/_template/README.md`: self-contained tasks, granularity matched to the implementing model, explicit `depends_on`, executable acceptance commands, no duplication of the rules. The default is `index.md` + `tasks/NN-<slug>.md`; you may use another layout if it suits the implementer better.
4b. **Always include a compose task:** create `docker-compose.yml` (and mocks, seed scripts, `.env.example` entries) exactly as `local-environment.md` says, plus the e2e tests that run against it. Its acceptance command is `docker compose config -q && uv run python scripts/check_rules.py`.
5. **Write each task** with: goal, requirements, dependencies, files (exact paths), signatures and types, behavior (including errors with their codes), tests to write (with their `REQ-*` markers) and the command that proves it is done.
6. **Write `index.md`:** how to use the spec, ordered task table with dependencies, coverage tables (every `REQ-*` and every `operationId` mapped to tasks), open questions and the final check command.
7. **Verify before delivering:** `uv run python scripts/check_traceability.py`. Every `REQ-*` and `operationId` must appear in the folder (the test part passes once the code exists).

## Output
The folder `specs/implementation/<domain>/`. It does not modify the design spec nor write code.
