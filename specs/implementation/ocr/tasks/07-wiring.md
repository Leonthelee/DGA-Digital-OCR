# Task 7: wiring

**Depends on:** 3, 4, 5, 6. **Requirements:** REQ-OCR-025, REQ-OCR-027.

## Files
- `src/container.py`: factories for every port implementation and service; `get_readiness_checks()` = work folder writable and Postgres ping (ClamAV stays out: its failure is answered per request with 503); a shared `asyncio.Event` the create service sets to wake workers; `shutdown()` disposes the engine.
- `src/main.py`: `DOMAINS = [DomainRoute(name="ocr", error_prefix="OCR", router=..., title="OCR API", api_version="1.0.0")]`. Lifespan: `RecoverUnfinishedJobs`, then `ocr_max_running_jobs` worker tasks running `ProcessNextJob` (wait on the event or the poll interval when idle), and a periodic `PurgeExpiredResults`; all cancelled on shutdown.
- Remove the template's `documents`-specific tests that no longer apply; adapt the shared integration tests (`test_multi_domain.py`, `test_readiness.py`, `test_error_conventions.py`, `test_require_subject.py`) to the `ocr` domain.

## Tests
`tests/integration/test_ocr_app.py`: the app starts with fakes, `/ocr/v1/docs` answers, readiness reports both checks; workers never run more than `ocr_max_running_jobs` jobs at once (REQ-OCR-025).

## Acceptance
`uv run pytest tests/unit tests/integration -m "not ocr_tools" -q && uv run mypy src && uv run lint-imports`
