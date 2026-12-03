# Task 8: HTTP adapter

**Depends on:** 3. **Requirements:** REQ-EXT-010, REQ-EXT-012, REQ-EXT-014, REQ-EXT-016, REQ-EXT-017. **Operations:** `getExtraction`, `createExtractionValidation`.

Rules to read first: `openapi.md`, `api-design.md`, `errors.md`. Model: `src/adapters/ocr/http/` and `src/adapters/flows/http/` (`route.py` of `flows` task 8 is the model for the JSON guard).

## Files under `src/adapters/extraction/http/`
- `schemas.py` (Pydantic v2, camelCase aliases; input schemas `extra="forbid"`): `ValidationRequestIn` (`decision`, `comment`, `proposalCorrections`, `lineCorrections`), `ProposalCorrectionIn`, `LineCorrectionIn`, and the outputs `ExtractionOut`, `PageTextOut`, `HtrLineOut`, `NodeResultOut`, `ProposalOut`, `EvidenceOut`, `ValidationOut`. Names, types, enums, `required` exactly as `specs/design/extraction/openapi.yaml`; `owner`, `idempotency_key` and `request_sha256` never appear in an output. `ExtractionOut.of(extraction)` maps explicitly.
- `route.py`: `JsonBodyRoute` as in `flows` (401 before the body, `EXT-401-001`; a `POST` whose content type is not `application/json` → `EXT-415-001`; invalid JSON → `EXT-400-001`; other `RequestValidationError` → `EXT-422-001` with one `FieldIssue` per error, never echoing the value, REQ-EXT-014), with one difference: a validation error whose location is `proposalCorrections.<n>.field` (a field that is not one of the six proposable ones) becomes an entry of `EXT-422-002` instead (REQ-EXT-014); when a request has both kinds, `EXT-422-001` wins. The guard never logs the body (REQ-EXT-017).
- `router.py`: 
  - `GET /jobs/{jobId}`: `operation_id="getExtraction"`, `identity("extraction.documents:read")`, `jobId` plain string path parameter, `GetExtraction.execute(subject, job_id)`, `Cache-Control: no-store`, responses 401, 403, 404, 500, 503.
  - `POST /jobs/{jobId}/validations`: `operation_id="createExtractionValidation"`, `identity("extraction.documents:validate")`, header `Idempotency-Key` (`UUID`, required), body `ValidationRequestIn`, 201 with `Location` (`{root_path}/jobs/{jobId}`) and the record, responses 400, 401, 403, 404, 409, 415, 422, 500, 503. The router maps `ValidationRequestIn` to `NewValidation` and calls `CreateExtractionValidation.execute(subject, str(key), job_id, request)`.

## Tests: `tests/integration/adapters/extraction/test_http.py` (marker `integration`; services replaced by fakes)
| Test | Setup → expectation | REQ |
|---|---|---|
| read | 200 with the camelCase record: pages with `ocrText`, lines, flags, `htr` and `analysis` objects or `null`, proposals with evidence, `validation` `null`; no `owner` | REQ-EXT-010 |
| 404 | `ExtractionNotFoundError` → 404 `EXT-404-001`, problem shape, `Cache-Control: no-store` | REQ-EXT-010 |
| validate | 201, `Location`, body of the record with `validation` | REQ-EXT-012 |
| 401 | no token and token without `sub` → `EXT-401-001` on both operations, before the body is parsed | REQ-EXT-016 |
| 400 / 415 | invalid JSON → `EXT-400-001`; `text/plain` → `EXT-415-001` | REQ-EXT-014 |
| 422 | missing `decision`, bad enum, missing or non-UUID `Idempotency-Key`, `comment` of 501 characters → `EXT-422-001` with one entry per field; a correction with `field: "author"` → `EXT-422-002` with `/proposalCorrections/0/field`; the fake raising `InvalidCorrectionError` for a missing line → `EXT-422-002` | REQ-EXT-014 |
| 409 | the fake raises the three 409 errors → statuses and codes | REQ-EXT-013, REQ-EXT-015 |
| 503 | `ExtractionUnavailableError` → 503 `EXT-503-001` with `Retry-After` | REQ-EXT-009 |
| no text in logs | with a record containing a marker string, the access and error logs of the requests do not contain it, including the failing ones | REQ-EXT-017 |
- `tests/integration/test_openapi_contract.py` passes for `extraction` (after task 9 registers the domain; run it there).

## Acceptance
`uv run pytest tests/integration/adapters/extraction -m integration -q && uv run mypy src && uv run lint-imports`
