# Errors: flows

Catalog of RFC 9457 errors. Codes are permanent: `{DOMAIN}-{HTTP}-{sequence}`. Never reuse a code or change its meaning. Every error response carries `Cache-Control: no-store`. The sequence `000` is for generic errors of the framework that belong to no operation.

A node that fails inside a run is **not** an HTTP error: it is recorded as the outcome of its step (`model.md`).

| Code | HTTP | When |
|---|---|---|
| FLOW-400-001 | 400 | The body is not valid JSON. |
| FLOW-401-001 | 401 | The request arrived without a readable token, or the token has no `sub`. |
| FLOW-404-000 | 404 | The route does not exist in this service (generic). |
| FLOW-404-001 | 404 | The run does not exist, belongs to someone else, or the `jobId` is not a UUID. These cases share the answer on purpose. |
| FLOW-404-002 | 404 | The node or flow version does not exist. |
| FLOW-405-000 | 405 | The method is not allowed on that route (generic). |
| FLOW-409-001 | 409 | The version is not greater than every existing version of the same node or flow. |
| FLOW-409-002 | 409 | The identity deciding is the author of the version (four eyes). |
| FLOW-409-003 | 409 | The version is not in the state the decision needs: `draft` to approve or reject, `approved` to retire. |
| FLOW-409-004 | 409 | The flow references a node version that is not `approved`. |
| FLOW-409-005 | 409 | The `Idempotency-Key` was already used by this identity with a different body. |
| FLOW-409-006 | 409 | The node version to retire is referenced by the active version of a flow. |
| FLOW-415-001 | 415 | The body is not `application/json`. |
| FLOW-422-001 | 422 | A top-level field does not meet the contract (with `errors[]`), or `Idempotency-Key` is missing or not a UUID. |
| FLOW-422-002 | 422 | A parameter is unknown, missing, of the wrong type or outside the bounds of its node kind (with `errors[]`). |
| FLOW-422-003 | 422 | The flow breaks a composition rule or references a node version that does not exist or is `retired` (the rule is named in `detail`). |
| FLOW-422-004 | 422 | The model store has no weights file with the SHA-256 of the contract. |
| FLOW-500-001 | 500 | Unexpected failure (generic). Only a fixed message and the `trace`. |
| FLOW-503-001 | 503 | The contract registry is unavailable. With `Retry-After`. |
