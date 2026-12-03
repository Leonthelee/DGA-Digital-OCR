# Errors: ocr

Catalog of RFC 9457 errors. Codes are permanent: `{DOMAIN}-{HTTP}-{sequence}`. Never reuse a code or change its meaning. Every error response carries `Cache-Control: no-store`. The sequence `000` is for generic errors of the framework that belong to no operation.

A scan that fails a capture check is **not** an HTTP error: the job was accepted and ends in `rejected` with its reasons (`model.md`).

| Code | HTTP | When |
|---|---|---|
| OCR-400-001 | 400 | The multipart body could not be parsed. |
| OCR-401-001 | 401 | The request arrived without a readable token, or the token has no `sub`. Checked before the body is read. |
| OCR-404-000 | 404 | The route does not exist in this service (generic). |
| OCR-404-001 | 404 | The job does not exist, has expired, belongs to someone else, or the `jobId` is not a valid UUID; for the result, also when the result was already deleted. These cases share the answer on purpose. |
| OCR-405-000 | 405 | The method is not allowed on that route (generic). |
| OCR-409-001 | 409 | The `Idempotency-Key` was already used by this identity with a different `hashSha256`. |
| OCR-409-002 | 409 | The result was asked for a job that is not `completed`. |
| OCR-413-001 | 413 | The file is larger than `APP_OCR_MAX_FILE_BYTES`. |
| OCR-415-001 | 415 | The body is not `multipart/form-data`. |
| OCR-422-001 | 422 | A field does not meet the contract (with `errors[]`): `file` or `hashSha256` missing, `hashSha256` not 64 hexadecimal digits, `fineDetail` not a boolean, `mode` not `auto`, `normalized` or `oldHandwriting`, `Idempotency-Key` missing or not a UUID. |
| OCR-422-002 | 422 | The hash does not match the received content. |
| OCR-422-003 | 422 | The file is not a PDF that can be parsed, or it has no pages. |
| OCR-422-004 | 422 | The PDF is encrypted or protected by a password. |
| OCR-422-005 | 422 | The PDF already carries a digital signature. |
| OCR-422-006 | 422 | The PDF has more pages than `APP_OCR_MAX_PAGES`. |
| OCR-422-007 | 422 | The antivirus found malware in the file. |
| OCR-500-001 | 500 | Unexpected failure (generic). The response carries only a fixed message and the `trace`. |
| OCR-503-001 | 503 | The antivirus is disabled, unreachable or failing; the file is not processed. With `Retry-After`. |
| OCR-503-002 | 503 | The job registry is unavailable. With `Retry-After`. |
| OCR-503-003 | 503 | No version of the OCR flow is active, so no job can be created (REQ-OCR-029). With `Retry-After`. |
