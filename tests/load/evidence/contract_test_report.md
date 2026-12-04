# Contract Testing Evidence (`ocr` Domain)

## Tooling & Scope
- **Tools:** `jsonschema` (Draft 2020-12 + `FormatChecker`), `jsonref`, `PyYAML`, `pytest` (`ZoranPandovski/awesome-testing-tools` -> Contract Testing Tools).
- **Source Contract:** `specs/design/ocr/openapi.yaml` (with relative `$ref` resolved to `specs/design/_shared/canonico.yaml`).
- **Suites Executed:**
  1. `tests/integration/test_openapi_contract.py` — static parity between FastAPI generated OpenAPI and `specs/design/ocr/openapi.yaml`.
  2. `tests/integration/test_ocr_runtime_contract.py` — runtime HTTP contract validation against resolved `Job` and `Problem` (RFC 9457) schemas, media types, and response headers.

## Validated Contract Matrix

| Operation | Status | Media Type & Headers Verified | Schema / Error Code Verified |
|---|---|---|---|
| `POST /ocr/v1/jobs` | `202` | `application/json`, `Location: /ocr/v1/jobs/{jobId}` | `Job`, `inputHashSha256` |
| `POST /ocr/v1/jobs` (idempotent replay) | `202` | `application/json`, same `jobId` | `Job` |
| `POST /ocr/v1/jobs` (idempotency conflict) | `409` | `application/problem+json` | `Problem` (`OCR-409-001`) |
| `POST /ocr/v1/jobs` (missing token) | `401` | `application/problem+json` | `Problem` (`OCR-401-001`) |
| `POST /ocr/v1/jobs` (non-multipart body) | `415` | `application/problem+json` | `Problem` (`OCR-415-001`) |
| `POST /ocr/v1/jobs` (payload > max bytes) | `413` | `application/problem+json` | `Problem` (`OCR-413-001`) |
| `POST /ocr/v1/jobs` (SHA-256 mismatch) | `422` | `application/problem+json` | `Problem` (`OCR-422-002`) |
| `GET /ocr/v1/jobs/{jobId}` (owner completed) | `200` | `application/json`, `Cache-Control: no-store` | `Job` (`outputHashSha256`, `completedAt`) |
| `GET /ocr/v1/jobs/{jobId}` (missing token) | `401` | `application/problem+json` | `Problem` (`OCR-401-001`) |
| `GET /ocr/v1/jobs/{jobId}` (non-owner / missing) | `404` | `application/problem+json` | `Problem` (`OCR-404-001`) |
| `GET /ocr/v1/jobs/{jobId}/results` (not ready) | `409` | `application/problem+json` | `Problem` (`OCR-409-002`) |
| `GET /ocr/v1/jobs/{jobId}/results` (completed) | `200` | `application/pdf`, `Cache-Control: no-store`, `Repr-Digest: sha-256=:<b64>:` | Binary SHA-256 == `outputHashSha256` |
| `GET /ocr/v1/jobs/{jobId}/results` (missing) | `404` | `application/problem+json` | `Problem` (`OCR-404-001`) |

## Execution Output
Command:
```bash
uv run pytest tests/integration/test_openapi_contract.py tests/integration/test_ocr_runtime_contract.py -v
```
Result: `7 passed, 3 skipped` in `2.39s` (`ocr` static + all 6 runtime contract tests passed; `extraction`, `flows`, and `vision` skipped per `specs/implementation/in_progress.yaml`).

## Known Phase C Contract Note
`specs/design/ocr/openapi.yaml` already defines `JobRequest.mode` (`auto | normalized | oldHandwriting`) for upcoming Phase C routing (`flows` domain), while `src/adapters/ocr/http/router.py` implements `file`, `hashSha256`, and `fineDetail` (multipart requestBody shape check is not flagged because `test_openapi_contract.py` inspects JSON request bodies).
