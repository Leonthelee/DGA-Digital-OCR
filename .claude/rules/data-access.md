---
paths:
  - "src/repositories/**"
  - "src/infrastructure/datasources/**"
  - "migrations/**"
---

# Data access (Mongo, Postgres, SQL Server)

> Assumption: async I/O; SQL Server (pyodbc) in an isolated thread pool inside its repository. Change here first if that changes.

## General rules
1. Data access only in `repositories/`; connections and clients in `infrastructure/datasources/`.
2. One client or engine per process and source, created in app `lifespan`, closed on shutdown; never per request.
3. Mandatory timeouts on every query and connection (`core/settings.py`); pools with configurable limits.
4. Always parameterized queries; never concatenate client data into SQL or filters.
5. Mandatory pagination on listings, capped (`size` maximum 200); deterministic ordering (`ORDER BY`/`sort` with key tiebreaker).
6. Read only needed fields (projection or column `select`). No N+1: batch queries or `IN`.
7. Read by default; if the spec says read-only, the database user has read-only permissions.
8. Repositories return domain models, mapping in one place; translate driver errors to application errors (`errors.md`).
9. Multi-source: each source has its datasource and repository. No cross-source database joins; combine in the service. On source failure the design spec says degrade or return 503.
10. No distributed transactions; cross-source consistency needs are declared in the spec.
11. Migrations, indexes and reference data live in top-level `migrations/`, run as a separate job, never at API startup (`migrations.md`).

## Mongo
- `pymongo` native async API (`AsyncMongoClient`); no Motor or ODMs (Beanie, mongoengine) except via ADR.
- `maxTimeMS` on every operation; always explicit projection.
- Indexes created by `migrations/mongo/`, not at runtime, not by `jobs/`.
- `_id` and `ObjectId` never leave the repository; API uses business keys.
- Documents vary (missing fields, mixed types): mapper applies defaults and validates; skip unrecoverable records with a `WARNING` log (never a 500 from a dirty document).
- Aggregations: `$match` and `$project` first. Map client filters against an allowlist; never pass through client `$` operators.

## Postgres
- SQLAlchemy 2.x, 2.0 style (`select()`, `AsyncSession`) with `asyncpg`.
- One `AsyncSession` per request or use case, created by the datasource, injected into the repository; never shared across tasks.
- Explicit loading (`selectinload`/`joinedload`); no implicit lazy loading.
- Schema only via **Alembic**; `create_all` forbidden outside tests.
- Repository (or Unit of Work) controls transactions; service never opens or closes sessions.

## SQL Server
- `pyodbc` with sync SQLAlchemy, Microsoft ODBC Driver 18 in the image.
- Every call via `anyio.to_thread.run_sync(..., limiter=...)` with configurable `CapacityLimiter`, inside the repository; routers and services don't know it is sync.
- Parameterized queries; `OFFSET/FETCH` with deterministic `ORDER BY`. No `NOLOCK` by default; only with justification in the spec.
- Normalize legacy data in the mapper: padded `CHAR` (trim); dates without timezone read in the source's configured zone and converted to UTC there; encoded nulls (`''`, `0`, sentinel dates).
- Connection strings and certificate options (`TrustServerCertificate`) via configuration, never code.
