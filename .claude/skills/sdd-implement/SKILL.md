---
name: sdd-implement
description: Implements a domain from its approved implementation spec, with unit, integration and e2e tests. Use when specs/implementation/<domain>/index.md exists.
---

# Spec-driven implementation

## Precondition
`specs/implementation/<domain>/index.md` exists. If not, use `sdd-design-to-impl` first. The design spec and the contract are not modified. Do not change the layout of the implementation spec.

## Procedure
1. Read `index.md`: the order of work, the dependencies and the open questions. If an open question blocks the work, stop and report it.
2. Execute the tasks in the order `index.md` gives. Read one task at a time and touch only the files it lists. Independent tasks may be done in any order or in parallel.
3. Follow each task's behavior and write its tests first when it says so (TDD): every test carries `@pytest.mark.req("REQ-...")`.
4. A task is finished only when its acceptance command passes. If it fails, fix the code, not the test, unless the test contradicts the spec.
5. Before touching an existing symbol: `codegraph_context`, then `codegraph_impact` + `codegraph_callers`. After each task: `codegraph sync`, then `codegraph affected <files>` and run those tests.
6. The shared files `src/container.py` and `src/main.py` are changed only by the task that says so (wiring).
7. At the end run the final check from `index.md`.

## Forbidden
- Adding, removing or renaming routes, parameters or `operationId` relative to the contract.
- Importing in a way that bypasses the layer contracts (`uv run lint-imports`).
- Credentials in code; returning internal database ids; leaking database errors to the client.
- Writing code for a requirement that is not in the implementation spec: ask instead.

## Delivery
The domain is ready for `sdd-verify`. Report which `REQ-*` were implemented and which are blocked, with the reason.
