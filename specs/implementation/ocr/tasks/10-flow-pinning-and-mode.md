# Task 10: pin the flow at creation, the `mode` field and `requested_mode`

**Depends on:** 9, `flows` 06 (the registry and run tables exist). **Requirements:** REQ-OCR-001, REQ-OCR-010, REQ-OCR-015, REQ-OCR-018, REQ-OCR-029. **Operations:** `createOcrJob` (`getOcrJob` and `getOcrJobResult` unchanged).

The `/ocr/v1` contract keeps every operation, field and answer; the only addition is the optional form field `mode` (`auto`, `normalized`, `oldHandwriting`; default `auto`) and the new error `OCR-503-003` (`specs/design/CHANGELOG.md`, change 3; REQ-FLOW-018). After this task the job language no longer comes from settings.

## Files
- `src/domains/ocr/errors.py`: `FlowUnavailableError(UnavailableError)`, code `OCR-503-003`, `Retry-After` from the limits; `OCR-422-001` already covers `mode` (the HTTP guard reports it, below). Do not reuse `OCR-503-002`.
- `src/domains/ocr/models.py`: remove `OcrLimits.language`.
- `src/domains/ocr/services/create_ocr_job.py`: `CreateOcrJob` gains `pin_flow: PinActiveFlow` and `start_run: StartFlowRun` (services of `flows`, injected by the container). New order of `execute`:
  1. idempotency replay (as today; a replay never pins again);
  2. `pinned = await pin_flow.execute()`; `NoActiveFlowError` raises `FlowUnavailableError(limits.retry_after_seconds)` and creates nothing, before any byte of the file is stored (REQ-OCR-029);
  3. receive the file, hash, scan, inspect (as today);
  4. `await start_run.execute(pinned, job_id, owner, request.requested_mode, declared)` (the run manifest is created with the job, REQ-FLOW-011), then `jobs.add(job)`. The run is written first so a worker that claims the job always finds it (flows index, decision 4); a failure after it leaves a harmless run row;
  5. `language` of the job is `params["language"]` of the first node of kind `ocr` of `pinned.flow.branches.normalized`, else of `old_handwriting`; `requested_mode=request.requested_mode`.
- `src/repositories/ocr/orm_models.py`: column `requested_mode` (`String(24)`, default `auto`, stored `auto`, `normalized`, `old_handwriting`; the mapper converts to and from `oldHandwriting`); add the index `Index("ix_ocr_jobs_has_result_completed_at", "has_result", "completed_at")` to `__table_args__` (it exists in the first migration but not in the ORM: drift).
- `src/repositories/ocr/postgres_jobs.py`: write and read `requested_mode`.
- `migrations/postgres/versions/202612030400_add_ocr_job_requested_mode.py` (`down_revision` is the last revision of the chain: `202612030300` of `vision` task 5): adds `requested_mode` `String(24) NOT NULL DEFAULT 'auto'` with `ck_ocr_jobs_requested_mode` (`auto`, `normalized`, `old_handwriting`); `downgrade` drops both. Backward compatible (expand): old rows are `auto`.
- `src/adapters/ocr/http/router.py`: form field `mode: Annotated[RequestedMode, Form()] = RequestedMode.AUTO` on `POST /jobs`; `NewJobRequest(requested_mode=mode)`. `JobOut` is unchanged. In `route.py` a `mode` that is not one of the three values produces the usual `OCR-422-001` entry `/mode` (no change needed if `_issues` already maps the form field; add the test). Declare `503` response already present; the `FlowUnavailableError` is its new cause.
- `src/container.py`: `get_limits()` without `language`; `get_create_ocr_job()` passes `pin_flow=get_pin_active_flow()`, `start_run=get_start_flow_run()`.
- `src/core/settings.py`, `.env.example`, `docker-compose.yml`: remove `ocr_language` / `APP_OCR_LANGUAGE` (`ocr_pdfa_level` went in task 9). `docker-compose.yml` edits are only these; the new variables belong to `flows` task 11.

## Tests
| Test | Setup → expectation | REQ |
|---|---|---|
| `tests/unit/domains/ocr/test_create_ocr_job.py` (fake pin and start services) | the job is created with the pinned flow's run started first (call order: `start_run` before `jobs.add`) and `requested_mode` stored; `language` read from the pinned `ocr` node; a replay does not pin; `NoActiveFlowError` → `FlowUnavailableError` and the work folder holds no file | REQ-OCR-029, REQ-OCR-001 |
| `tests/integration/adapters/ocr/test_http.py` | `mode` absent → `auto`; each valid value passes through; `mode=fast` → 422 `OCR-422-001` with `/mode`; `FlowUnavailableError` → 503 `OCR-503-003` with `Retry-After`, `application/problem+json` | REQ-OCR-001, REQ-OCR-010, REQ-OCR-029 |
| `tests/integration/repositories/ocr/test_postgres_jobs.py` | `requested_mode` round trip for the three values; `upgrade head` then `downgrade -1` then `upgrade head` on an empty database | REQ-OCR-001 |
| `tests/integration/repositories/ocr/test_schema_drift.py` | on a database at `head`, Alembic `compare_metadata` of the ORM tables of `ocr` (`ocr_jobs`, `ocr_job_reasons`) reports no difference, indexes included | REQ-OCR-009 |
| `tests/integration/test_openapi_contract.py` | passes for `ocr` with the new field | REQ-OCR-001 |
| `tests/e2e/ocr/test_jobs.py` | the existing tests pass unchanged; add `mode=normalized`, `mode=oldHandwriting` (the bootstrap flow has the same two branches) complete, and `mode=fast` → 422; the 503-003 path is covered by the integration test (the stack always has an active flow) | REQ-OCR-001, REQ-OCR-010 |

## Acceptance
`uv run pytest tests/unit tests/integration -m "not ocr_tools" -q && uv run mypy src && uv run lint-imports && uv run ruff check . && uv run ruff format --check .`
