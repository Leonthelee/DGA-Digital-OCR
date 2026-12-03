---
paths:
  - "migrations/**"
---

# Migrations

Top-level `migrations/` **outside `src/`**: `postgres/` (Alembic: `env.py`, `versions/`), `mongo/` (versioned scripts + small runner).

## Rules
1. Separate from the application: not in `src/`, never imported by it; deployed and run on its own.
2. Never at API startup. Run as Kubernetes `Job` before rollout (e.g. ArgoCD `PreSync` hook), same image with different command, or a dedicated migration image.
3. Least privilege: migration job user has DDL rights; API user only needed data rights.
4. Backward compatible (expand and contract): old and new API share the schema during rollout. Add first; remove in a later release once unused.
5. One purpose per migration, small. File names `YYYYMMDDHHMM_<slug>`: UTC timestamp, lowercase `snake_case` slug.
6. Forward in production. Every migration also implements `downgrade`; CI tests upgrade and downgrade on an empty database (`testcontainers`).
7. Re-runnable where possible: Mongo scripts idempotent (create index if absent, upsert reference data); runner records applied versions in a `schema_migrations` collection.
8. Naming per `conventions.md`: `snake_case` tables, columns, fields; constraint and index prefixes `pk_`, `fk_`, `uq_`, `ck_`, `ix_`, configured once in the SQLAlchemy naming convention.
9. Reference data (catalogs the service needs) = migration with idempotent upserts. Test data comes from tests, never migrations.
10. Legacy sources are not ours: no migration touches an existing SQL Server or Mongo legacy schema; exception needs an ADR (`manage_adr`).
11. Mongo and Postgres indexes are created here, not by `jobs/`, not at runtime (`data-access.md`).
12. Data migrations touching many rows: batches, resumable, log progress with `job` and `run_id` (`jobs.md`).
