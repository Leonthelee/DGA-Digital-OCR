# Errors: extraction

Catalog of RFC 9457 errors. Codes are permanent: `{DOMAIN}-{HTTP}-{sequence}`. Never reuse a code or change its meaning. Every error response carries `Cache-Control: no-store`. The sequence `000` is for generic errors of the framework that belong to no operation.

A node that fails is **not** an HTTP error: its result in the record ends `failed` with a reason (`model.md`).

| Code | HTTP | When |
|---|---|---|
| EXT-400-001 | 400 | The body is not valid JSON. |
| EXT-401-001 | 401 | The request arrived without a readable token, or the token has no `sub`. |
| EXT-404-000 | 404 | The route does not exist in this service (generic). |
| EXT-404-001 | 404 | The job has no extraction, does not exist, or the `jobId` is not a UUID. These cases share the answer on purpose. |
| EXT-405-000 | 405 | The method is not allowed on that route (generic). |
| EXT-409-001 | 409 | The extraction is not `pendingValidation`, so it cannot be validated again. |
| EXT-409-002 | 409 | The identity validating is the owner of the OCR job. |
| EXT-409-003 | 409 | The `Idempotency-Key` was already used by this identity with a different body. |
| EXT-415-001 | 415 | The body is not `application/json`. |
| EXT-422-001 | 422 | A field does not meet the contract (with `errors[]`), a `rejected` validation has no `comment`, or `Idempotency-Key` is missing or not a UUID. |
| EXT-422-002 | 422 | A correction names a field that cannot be proposed or a line that does not exist (with `errors[]`). |
| EXT-500-001 | 500 | Unexpected failure (generic). Only a fixed message and the `trace`. |
| EXT-503-001 | 503 | MongoDB is unavailable. With `Retry-After`. |
