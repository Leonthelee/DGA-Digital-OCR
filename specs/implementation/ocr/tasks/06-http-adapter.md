# Task 6: HTTP adapter

**Depends on:** 3. **Requirements:** REQ-OCR-001, REQ-OCR-006, REQ-OCR-010, REQ-OCR-020 to REQ-OCR-024. **Operations:** `createOcrJob`, `getOcrJob`, `getOcrJobResult`.

## Files under `src/adapters/ocr/http/`
- `schemas.py`: `JobOut`, `ReasonOut` (camelCase aliases, fields and enums exactly as `openapi.yaml`).
- `route.py`: `JobUploadRoute`: reads the identity from the header first (401 OCR-401-001 before the body, REQ-OCR-024); a content type that is not `multipart/form-data` → OCR-415-001; `Content-Length` above `max_file_bytes` plus form overhead → OCR-413-001 before reading, and the same limit counted while reading (REQ-OCR-006); form validation errors → OCR-422-001 with one entry per field (REQ-OCR-010); a body the parser cannot read → OCR-400-001.
- `router.py`:
  - `POST /jobs` (`createOcrJob`, 202, `Location: /ocr/v1/jobs/{jobId}`), form fields `file`, `hashSha256` (pattern of 64 hex), `fineDetail` (boolean, default false), header `Idempotency-Key`.
  - `GET /jobs/{jobId}` (`getOcrJob`, 200).
  - `GET /jobs/{jobId}/results` (`getOcrJobResult`, 200 `application/pdf` streamed from disk, `Repr-Digest: sha-256=:<base64>:`).
  - Every route declares the contract's responses and the scope through `identity("ocr.jobs:write")` or `identity("ocr.jobs:read")`.

## Tests
- `tests/integration/adapters/ocr/test_http.py` with the services replaced by fakes: statuses, bodies, headers, each error code reachable from HTTP (400, 401, 404, 409 x2, 413, 415, 422-001, 503) with markers.
- `tests/integration/test_openapi_contract.py` passes for `ocr`.

## Acceptance
`uv run pytest tests/integration/adapters/ocr tests/integration/test_openapi_contract.py -m integration -q`
