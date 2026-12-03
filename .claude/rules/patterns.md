---
paths:
  - "src/**"
---

# Design patterns

## Allowed
| Pattern | Use |
|---|---|
| Ports and adapters | Base (`architecture.md`) |
| Application service | One file per use case in `domains/<domain>/services/`; orchestrates, no direct I/O |
| Repository | One port per data need, in `repositories/` |
| Constructor injection | Services receive ports; `container.py` assembles |
| Explicit mapper | Pure: ORM/document → domain (repository), domain → schema (router) |
| Query object | Filters/pagination as domain dataclass (`PageRequest`, `StationFilter`) |
| Strategy | Implementation by configuration (e.g. DGA vs DMC) in `container.py` |
| Factory | Only in `container.py` |
| Unit of Work | Only for a transaction across several repositories of one database |

## Forbidden or discouraged
- **Active Record**; ORM models outside `repositories/`.
- **Generic repository** `Repository[T]`: ports expose only what the domain uses.
- **Singleton and service locator:** no global registry lookups in a service.
- **God services**, `Manager`/`Helper`/`Util` classes: split a service over ~150 lines or mixing use cases.
- **Deep inheritance:** prefer composition; over two levels needs justification.
- **Implicit magic:** metaclasses, monkey patching, signals, implicit event buses.

## Rules
1. **Port only if the domain needs something external.** No interface per class.
2. **Services do not use FastAPI's `Depends`.** Only in `adapters/<domain>/http/`, obtaining services from `container.py`.
3. **Combining sources is service logic.** Service gets two ports (e.g. Mongo, SQL Server); a repository never calls another.
4. **Queries and commands are separate.** Read service does not write; write service does not return lists.
5. **Anti-corruption layer:** legacy schema (Spanish fields, column names) → canonical English model only in repository mapper, never domain or router.
6. **Mappers are pure functions**, unit-tested.
7. **Pagination is a domain concept:** service takes `PageRequest`, returns `Page[T]`; router wraps in `{items, size, page, pages, total}`.
8. **No premature abstraction:** extract a pattern at two real uses.

## Decorators
Preferred for **cross-cutting concerns**: explicit, beside the function, keep business logic clean.

**Used for:** caching, retries, timeouts, timing/metrics, audit logging, infrastructure error translation, permission/scope checks.
**Not used for:** business rules, flow decisions, anything changing *what* the function does; that goes in the service.

9. **Where they live:** pure ones (`timed`, `retry`, `audited`) in `core/decorators.py`; technology-dependent (cache, Redis, Prometheus metrics) in `infrastructure/`. Domain uses only `core/` ones.
10. **How written:** `ParamSpec` and `TypeVar` typing, `functools.wraps`, `async` version for coroutines (`inspect.iscoroutinefunction`). A synchronous decorator cannot decorate an `async` function.
11. **No hidden state:** configuration (TTL, retries, metric name) is a decorator argument; no mutable globals.
12. **Explicit order:** top wraps below. Document when it matters (`@audited` outside `@retry`, `@retry` outside `@timed`).
13. **Tests:** each decorator unit-tested (behavior, signature preservation, errors); decorated function tested only for what it adds.
14. **Limit:** "decorate whenever possible" is not a goal. If it needs domain knowledge or its effect is unclear from its name, use an explicit call.
