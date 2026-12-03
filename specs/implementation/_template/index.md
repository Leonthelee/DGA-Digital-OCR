# Implementation spec: <domain>

Entry point. Generated from `specs/design/<domain>/`; regenerate it, never edit it by hand.
Layout chosen for: <implementing agent/model and why this granularity>.

## How to use this spec
1. Execute the tasks in the order below; each is self-contained.
2. Do not read ahead and do not touch files a task does not list.
3. A task is done only when its acceptance command passes.
4. Rules that apply to every task: `.claude/rules/`.

## Tasks
| # | Task | Depends on | Delivers |
|---|---|---|---|
| 1 | `tasks/01-<slug>.md` | none | <...> |

## Coverage (design → task)
| Requirement | Tasks |
|---|---|
| REQ-XXX-001 | 1 |

| Operation | Tasks |
|---|---|
| `<operationId>` | 1 |

## Open questions
<Anything the design spec leaves open. Stop and ask the owner before implementing what depends on it.>

## Final check (after the last task)
`uv run ruff check . && uv run ruff format --check . && uv run mypy src && uv run lint-imports && uv run pytest && uv run python scripts/check_traceability.py`
