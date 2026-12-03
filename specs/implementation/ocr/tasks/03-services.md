# Task 3: use cases

**Depends on:** 2. **Requirements:** REQ-OCR-001 to REQ-OCR-009, REQ-OCR-016, REQ-OCR-018 to REQ-OCR-023, REQ-OCR-025 to REQ-OCR-028. **Operations:** `createOcrJob`, `getOcrJob`, `getOcrJobResult`.

Files under `src/domains/ocr/services/`, one class with one `execute` each. Ports by constructor, clock injected.

## `create_ocr_job.py` — `CreateOcrJob`
1. With an `idempotency_key`: a live job of the same owner and key (younger than `idempotency_ttl_seconds`) returns that job when its input hash equals the declared one (case-insensitive), else `IdempotencyConflictError` (OCR-409-001) (REQ-OCR-009). The file is not stored.
2. Store the stream in the work folder while hashing it; more than `max_file_bytes` → `FileTooLargeError` (OCR-413-001) (REQ-OCR-006); hash different from the declared one → `HashMismatchError` (OCR-422-002) (REQ-OCR-002).
3. Scan with the antivirus: malware → `MalwareDetectedError` (OCR-422-007); unavailable → `AntivirusUnavailableError` (OCR-503-001, `Retry-After`) (REQ-OCR-008).
4. Inspect: unparsable or 0 pages → OCR-422-003; encrypted → OCR-422-004; signed → OCR-422-005; more than `max_pages` → OCR-422-006 (REQ-OCR-003, 004, 005, 007).
5. Any failure deletes the stored file. Success creates the job `queued`, logs `ocr_job_created`, wakes the workers, returns the job (REQ-OCR-001, REQ-OCR-028).

## `get_ocr_job.py` — `GetOcrJob`
Unknown id, invalid UUID or another owner → `JobNotFoundError` (OCR-404-001) (REQ-OCR-021, REQ-OCR-022).

## `get_ocr_job_result.py` — `GetOcrJobResult`
Same 404 rules; result deleted → 404; state other than `completed` → `ResultNotReadyError` (OCR-409-002). Returns the output path and its hash (REQ-OCR-023).

## `process_next_job.py` — `ProcessNextJob`
Claims the oldest `queued` job (returns `False` when none). Within `job_timeout_seconds` (REQ-OCR-026):
1. Inspect pages; `judge_capture`; reasons → `rejected` (REQ-OCR-011 to 014, REQ-OCR-021).
2. Run the OCR engine (REQ-OCR-015, REQ-OCR-017); failure → `failed` `processingError`.
3. Images of input and output must match (REQ-OCR-016) else `processingError`.
4. Validate the PDF/A output (the engine already wrote it as PDF/A); conversion refused by the engine or invalid → `failed` `pdfaValidationFailed` (REQ-OCR-018).
5. Scan the output; malware → `outputMalwareDetected`, unavailable → `antivirusUnavailable` (REQ-OCR-019).
6. `completed` with output hash, page count, engine and `completed_at` (REQ-OCR-020).
Timeout → `failed` `timeout`. The input is deleted in every final state; the output only when the job does not complete (REQ-OCR-027). Each transition logs `ocr_job_state_changed` with `job_id`, `owner`, `state`, `reasons`, hashes and never a file name or text (REQ-OCR-028). The number of workers bounds the jobs running at once (REQ-OCR-025, wired in task 7).

## `housekeeping.py`
- `RecoverUnfinishedJobs`: at startup, empties the work folder and marks `queued`/`running` jobs `failed` `processingError` (REQ-OCR-027).
- `PurgeExpiredResults`: deletes the output of jobs ended more than `result_ttl_seconds` ago and marks `has_result = false`; forgets idempotency keys older than their TTL (REQ-OCR-027, REQ-OCR-009).

## Tests
`tests/unit/domains/ocr/test_create_ocr_job.py`, `test_read_services.py`, `test_process_next_job.py`, `test_housekeeping.py` with in-test fakes. Every branch above with its `REQ-*` marker.

## Acceptance
`uv run pytest tests/unit/domains/ocr -q && uv run mypy src && uv run lint-imports`
