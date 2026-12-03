---
paths:
  - "src/**"
  - "tests/**"
  - "scripts/**"
---

# Coding rules

## Language and tooling
1. Python 3.12+. `ruff` (lint, format) and `mypy --strict` clean before any commit. No `# noqa`/`# type: ignore` without explanatory comment.
2. Fully typed. `X | None`, not `Optional[X]`. `Any` only at untyped-library boundaries, narrow.
3. Absolute imports from `src` (`from src.domains.stations.models import Station`); no circular imports; no imports inside functions unless justified.

## Modeling
4. **Domain:** `@dataclass(frozen=True, slots=True)`; no Pydantic, no FastAPI.
5. **Pydantic** only in `adapters/<domain>/http/schemas.py`, `infrastructure/http/schemas.py`, `core/settings.py`. Input schemas use `extra="forbid"`.
6. `StrEnum` for enumerations; `UPPER_SNAKE_CASE` constants.
7. Money/exact quantities: `Decimal`, never `float`.
8. **All times are UTC.** Every `datetime` timezone-aware UTC (`datetime.now(UTC)`); naive `datetime` and `pytz` forbidden. UTC in domain, owned databases, API, logs, messages, CronJob schedules. Only exception: legacy-source mapper with naive dates in a known zone (`zoneinfo`, zone from settings), converted to UTC immediately. Inject the clock (`Callable[[], datetime]`) when a service needs time.
9. No mutable global state or implicit singletons, except cached `get_settings()`.

## Asynchrony
10. All I/O `async`; pure functions (computation, mapping) sync.
11. Never block the event loop: `time.sleep`, `requests`, sync drivers in `async` routes forbidden. Unavoidable blocking code (pyodbc): `anyio.to_thread.run_sync` with concurrency limit, inside the repository (`data-access.md`).
12. Independent multi-source calls: `asyncio.TaskGroup`, each with timeout.

## Naming and structure
13. `snake_case` files, folders, functions, variables; `PascalCase` classes. Code, routes, JSON fields in English; user-facing text in Spanish.
14. One service per use case: verb-object class (`GetStationDetail`), one `execute`. Ports named by role (`StationRepository`); implementations prefixed by source (`DgaStationRepository`).
15. Functions ~40 lines max, one abstraction level; modules under ~300 lines. `utils.py`, `helpers.py`, `common.py` forbidden: code lives next to its user.
16. No dead code, commented-out code, `print()`.

## Errors
17. `except Exception` (except global handlers and `jobs/` entrypoints) and `except: pass` forbidden. Translate with `raise NewError(...) from exc`.
18. `None` never signals failure: raise an application error (`errors.md`).

## Comments and documentation
19. Comments only for the why. Docstrings on ports and services.
20. Behavior change updates its spec in the same PR (`sdd.md`).
