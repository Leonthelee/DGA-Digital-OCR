# Task 4: job registry on Postgres

**Depends on:** 2. **Requirements:** REQ-OCR-009, REQ-OCR-027 (rows kept, results flagged), supports all job reads.

## Files
- `src/infrastructure/datasources/postgres.py`: `create_engine(url, resilience)` (asyncpg, pool limits, connect and statement timeouts from `ResilienceSettings.postgres`), `ping`.
- `src/repositories/ocr/orm_models.py`: tables `ocr_jobs` and `ocr_job_reasons` (`model.md`), naming convention `pk_`, `fk_`, `uq_`, `ix_`; `ix_ocr_jobs_state_created_at`; unique `uq_ocr_jobs_owner_idempotency_key`.
- `src/repositories/ocr/postgres_jobs.py`: `PostgresJobRepository` implementing `JobRepository`: `add`, `get`, `find_by_idempotency_key(owner, key, since)`, `claim_next` (`FOR UPDATE SKIP LOCKED`, oldest first), `save_outcome`, `fail_unfinished`, `ended_with_result_before(moment)`, `mark_result_deleted`, `forget_idempotency_keys_before(moment)`. Driver errors (`OperationalError`, `InterfaceError`, `OSError`, timeouts) → `RegistryUnavailableError` (OCR-503-002).
- `migrations/postgres/`: Alembic `env.py`, `alembic.ini`, `versions/202612030000_create_ocr_jobs.py` with `upgrade` and `downgrade`.

## Tests
`tests/integration/repositories/ocr/test_postgres_jobs.py` on a real Postgres (testcontainers `postgres:16.4`, migration applied): round trip, idempotency lookup window, claim order and skip-locked with two sessions, outcome with reasons, purge queries, unavailable database → 503-002.

## Acceptance
`uv run pytest tests/integration/repositories/ocr -m integration -q`
