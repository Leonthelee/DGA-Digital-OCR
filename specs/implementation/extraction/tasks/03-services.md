# Task 3: use cases

**Depends on:** 2. **Requirements:** REQ-EXT-009, REQ-EXT-010, REQ-EXT-011, REQ-EXT-012, REQ-EXT-013, REQ-EXT-014, REQ-EXT-015, REQ-EXT-017. **Operations:** `getExtraction`, `createExtractionValidation`.

Files under `src/domains/extraction/services/`, one class with one `execute` each; ports by constructor, clock injected. Log through `src.core.logging.get_logger("extraction")`; no log line carries text, lines, proposal values, quotations or corrections (REQ-EXT-017).

## `store_extraction.py`: `StoreExtraction(extractions: ExtractionRepository, text_reader: PdfTextReader, clock)`
`async execute(data: ExtractionInput) -> Extraction`, called by the OCR job before it is `completed` (`ocr` task 9; REQ-EXT-009):
1. `ocr_pages = await text_reader.read_pages(data.output_path)` (`TextReadError` is left to the caller).
2. From `data.completed` take, by kind: `visionLayout` (a `passed` entry: its payload is the list of pages with `flags`; none → no flags), `htr` (its payload `{"pages": [{"page", "lines": [...]}]}` when `passed`; lines become `HtrLine`s), `aiAnalysis` (payload `{"proposals": [...]}` when `passed`).
3. `PageText` for every page of the PDF/A: its OCR text, its HTR lines (empty in `normalized` mode or when `htr` failed or is absent) and the flags of the vision page (empty without annotations).
4. `NodeSummary` for `htr` and `analysis` from the `CompletedNode`s: `state` `completed` when the outcome is `passed`, else `failed` with the first reason code (`StepReason.code`) as `reason`; `result_sha256` from the step result when completed; `None` for a branch without the node.
5. `proposals` from the `aiAnalysis` payload when completed, else empty.
6. `content_sha256` from `rules.content_sha256`; state `pendingValidation`; `schema_version` `"1.0"`; `created_at` from the clock; `mode`, `flow_id`, `flow_version`, `input_sha256`, `output_sha256`, `owner` from `data`.
7. `extractions.add(...)`; the repository's `ExtractionUnavailableError` propagates. Log `extraction_stored` with `job_id`, state, page count, count of lines and proposals, `content_sha256`.

## `get_extraction.py`: `GetExtraction(extractions)`
`async execute(reader: str, job_id: str) -> Extraction`: a `job_id` that is not a UUID or without a record raises `ExtractionNotFoundError` (EXT-404-001; the three causes share the answer). No owner rule: access is by role (the scope, checked by the BFF). Every read logs `extraction_read` with `sub=reader`, `job_id` and the time, never text (REQ-EXT-010, REQ-EXT-011).

## `create_extraction_validation.py`: `CreateExtractionValidation(extractions, clock)`
`async execute(validator: str, idempotency_key: str, job_id: str, request: NewValidation) -> Extraction`, in this order:
1. Body rules (EXT-422-001, `FieldIssue` per field): `comment` is required (1 to 500 characters) when `decision` is `rejected`, optional but 1 to 500 when present, line text at most 2000, proposal value at most 500 (REQ-EXT-014).
2. Unknown job (invalid UUID or no record) → EXT-404-001.
3. Replay (REQ-EXT-015): when the stored `validation` has the same `validated_by` and `idempotency_key`, the same `request_sha256` (SHA-256 of the canonical JSON of the request) answers the stored record and changes nothing; a different one raises `IdempotencyConflictError` (EXT-409-003).
4. `validator == extraction.owner` → `OwnerCannotValidateError` (EXT-409-002) (REQ-EXT-013).
5. State other than `pendingValidation` → `ExtractionNotPendingError` (EXT-409-001).
6. `validate_corrections` issues → `InvalidCorrectionError` (EXT-422-002) (REQ-EXT-014).
7. Build `Validation(decision, validator, clock(), comment, corrections, validated_sha256=rules.validated_sha256(...), idempotency_key, request_sha256)`; `extractions.set_validation(job_id, validation, new_state)` where the new state is `validated` or `rejected`; `None` (a concurrent decision won) raises `ExtractionNotPendingError`. The machine output and `content_sha256` are never touched (REQ-EXT-012). Log `extraction_validated` with `job_id`, `sub`, decision, counts of corrections, `validated_sha256`.

## Tests: `tests/unit/domains/extraction/` with in-test fakes (dict repository that honors the conditional `set_validation`, fake text reader)
| Test | Setup → expectation | REQ |
|---|---|---|
| `test_store_extraction.py` | a completed `normalized` flow without nodes → pages with OCR text, empty lines and flags, `htr` and `analysis` `None`, no proposals, `pendingValidation`, hash equals `content_sha256` of the machine output | REQ-EXT-009 |
| same file | `oldHandwriting` flow with vision flags, an `htr` payload and an `aiAnalysis` payload → lines and flags on the right pages, `NodeSummary` from the completed entries, proposals copied; an `htr` entry `flagged` with reason `timeout` → `NodeSummary` failed `timeout` and empty lines | REQ-EXT-009 |
| same file | the log of the call holds no fixture text (capture structlog) | REQ-EXT-017 |
| `test_get_extraction.py` | found; unknown, `"not-a-uuid"` → the same `ExtractionNotFoundError`; the read is logged with `sub` and `job_id` and no text; another identity (not the owner) can read | REQ-EXT-010, REQ-EXT-011, REQ-EXT-017 |
| `test_create_extraction_validation.py` | `validated` by another identity → record `validated`, `validated_by`, `validated_at`, `validated_sha256` set, machine output and `content_sha256` equal to before; a line correction changes `validated_sha256` | REQ-EXT-012 |
| same file | a proposal correction for a field the machine did not propose (for example `region`) → 201 `validated`; the stored `validation.proposal_corrections` holds it as given by the person; the machine `proposals` and `content_sha256` are unchanged; `validated_sha256` equals the hash of the corrected record in which that field has `evidence: []` and `origin: "person"` | REQ-EXT-012 |
| same file | `rejected` without comment → 422-001; with comment → `rejected` | REQ-EXT-012, REQ-EXT-014 |
| same file | the job's owner → 409-002; second validation → 409-001 (the fake's conditional update); concurrent loser → 409-001 | REQ-EXT-013 |
| same file | a correction of a field that is not a `ProposalField`, or of line `(9, 0)` that does not exist → 422-002 with pointers | REQ-EXT-014 |
| same file | same key and body again → the same record, one write; same key, other body → 409-003 | REQ-EXT-015 |

## Acceptance
`uv run pytest tests/unit/domains/extraction -q && uv run mypy src && uv run lint-imports`
