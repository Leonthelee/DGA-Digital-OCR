# Errors: vision

Catalog of RFC 9457 errors. Codes are permanent: `{DOMAIN}-{HTTP}-{sequence}`. Never reuse a code or change its meaning. Every error response carries `Cache-Control: no-store`. The sequence `000` is for generic errors of the framework that belong to no operation.

A detector that fails is **not** an HTTP error: the annotations end `failed` with a reason (`model.md`).

| Code | HTTP | When |
|---|---|---|
| VIS-401-001 | 401 | The request arrived without a readable token, or the token has no `sub`. |
| VIS-404-000 | 404 | The route does not exist in this service (generic). |
| VIS-404-001 | 404 | The OCR job does not exist, belongs to someone else, or the `jobId` is not a UUID. These cases share the answer on purpose. |
| VIS-405-000 | 405 | The method is not allowed on that route (generic). |
| VIS-500-001 | 500 | Unexpected failure (generic). Only a fixed message and the `trace`. |
| VIS-503-001 | 503 | The annotation registry is unavailable. With `Retry-After`. |
