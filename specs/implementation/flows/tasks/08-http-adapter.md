# Task 8: HTTP adapter

**Depends on:** 4, 5. **Requirements:** REQ-FLOW-001, REQ-FLOW-002, REQ-FLOW-004, REQ-FLOW-005, REQ-FLOW-006, REQ-FLOW-008, REQ-FLOW-015, REQ-FLOW-016, REQ-FLOW-020. **Operations:** all nine of `specs/design/flows/openapi.yaml`.

Rules to read first: `.claude/rules/openapi.md`, `api-design.md`, `errors.md`. The model is `src/adapters/ocr/http/` (`route.py`, `router.py`, `schemas.py`): copy its shape.

## Files under `src/adapters/flows/http/`
- `schemas.py` (Pydantic v2, `alias_generator=to_camel`, `populate_by_name=True`; input schemas `extra="forbid"`): `NodeContractRequest`, `FlowRequest`, `DecisionRequest`, `NodeContractVersionOut`, `FlowVersionOut`, `FlowRunOut`, `RunStepOut`, `NodeRefModel`, `ModelRefModel`, `DeterminismModel`, `DecisionOut`, and the collection envelopes `{items, size, page, pages, total}` (`NodeContractVersionPage`, `FlowVersionPage`). Fields, enums, patterns and `required` exactly as the schemas of `specs/design/flows/openapi.yaml`; `params` is a free object (`dict[str, Any]`, its bounds are the service's: FLOW-422-002). Output mappers `of(domain_model)` explicit; `onFailure`, `author`, `contentSha256` always present; `model`, `decision`, `retirement` are `null` when absent.
- `route.py`: `JsonBodyRoute(APIRoute)`, the counterpart of `JobUploadRoute`: `subject_from_header(request)` first (401 `FLOW-401-001` before the body, REQ-FLOW-016); for `POST` a content type that does not start with `application/json` raises `UnsupportedMediaTypeError` (FLOW-415-001); a `RequestValidationError` whose error type is a JSON syntax error (`json_invalid`) or a Starlette 400 raises `MalformedRequestError` (FLOW-400-001); any other `RequestValidationError` (a missing or malformed field, a bad `Idempotency-Key`, a malformed `version` path parameter on a `POST`, a bad query value) raises `InvalidFieldError` (FLOW-422-001) with one `FieldIssue` per error as a JSON Pointer, never echoing the rejected value (REQ-FLOW-002). Reads (`GET`) skip the content-type check.
- `router.py` (prefix is added by the domain app; tags `nodes`, `flows`, `runs`; every route declares the responses of the contract and its scope through `identity("<scope>")`):

| Route | `operation_id` | Service | Scope | Status |
|---|---|---|---|---|
| `GET /nodes` | `listNodeContractVersions` | `ListNodeContractVersions` | `flows.contracts:read` | 200 |
| `POST /nodes/{nodeId}/versions` | `createNodeContractVersion` | `CreateNodeContractVersion` | `flows.contracts:write` | 201, `Location` |
| `GET /nodes/{nodeId}/versions/{version}` | `getNodeContractVersion` | `GetNodeContractVersion` | `flows.contracts:read` | 200 |
| `POST /nodes/{nodeId}/versions/{version}/decisions` | `createNodeContractDecision` | `DecideNodeContractVersion` | `flows.contracts:approve` | 201, `Location` |
| `GET /flows` | `listFlowVersions` | `ListFlowVersions` | `flows.contracts:read` | 200 |
| `POST /flows/{flowId}/versions` | `createFlowVersion` | `CreateFlowVersion` | `flows.contracts:write` | 201, `Location` |
| `GET /flows/{flowId}/versions/{version}` | `getFlowVersion` | `GetFlowVersion` | `flows.contracts:read` | 200 |
| `POST /flows/{flowId}/versions/{version}/decisions` | `createFlowDecision` | `DecideFlowVersion` | `flows.contracts:approve` | 201, `Location` |
| `GET /runs/{jobId}` | `getFlowRun` | `GetFlowRun` | `flows.runs:read` | 200 |

  `Location` is the URL of the version (`{root_path}/nodes/{nodeId}/versions/{version}` or `{root_path}/flows/{flowId}/versions/{version}`), also for decisions. Query parameters `page` (default 1), `size` (default 50, maximum 200, `Size` of the shared contract), `node`, `kind`, `state` (nodes), `flow`, `state` (flows) with the patterns of the contract. The `Idempotency-Key` header is `UUID` (required on the four `POST`s). Path parameters `nodeId`, `flowId` and `version` use the patterns of the contract; the router maps `PageRequest` and builds the envelope (`pages` from the service's `Page`). `GET /runs/{jobId}` keeps `jobId` a plain string path parameter so that a non-UUID reaches the service and answers FLOW-404-001 (REQ-FLOW-015), and answers with `Cache-Control: no-store`.
  The API exposes no `DELETE` and no `PUT`/`PATCH` (REQ-FLOW-020).

## Tests: `tests/integration/adapters/flows/test_http.py` (marker `integration`, services replaced with fakes through `app.dependency_overrides`)
| Test | Setup → expectation | REQ |
|---|---|---|
| status and body of every operation | success paths: 201 + `Location`, 200, lists with the envelope and filters, camelCase bodies, `null` model | REQ-FLOW-001, REQ-FLOW-005, REQ-FLOW-006, REQ-FLOW-008 |
| 401 | no `Authorization`, a token without `sub` → `FLOW-401-001` on all nine operations, before the body is read (send an unparsable body) | REQ-FLOW-016 |
| 400 and 415 | invalid JSON → `FLOW-400-001`; `text/plain` → `FLOW-415-001` on a `POST` | REQ-FLOW-002 |
| 422 | missing `kind`, bad `version`, empty `comment`, missing or non-UUID `Idempotency-Key`, `deterministic` false (service fake raises) → `FLOW-422-001` with one `errors` entry per field; a fake raising `InvalidParamsError` → `FLOW-422-002` with its entries; `InvalidFlowError` → `FLOW-422-003` with the rule in `detail` | REQ-FLOW-002, REQ-FLOW-006 |
| error mapping | the fakes raise each of 404-001, 404-002, 409-001 to 409-006, 422-004, 503-001 (with `Retry-After`) → status, `code`, problem shape, `Cache-Control: no-store` | REQ-FLOW-015, REQ-FLOW-004 |
| replay | the fake returns the same version for a repeated key → the router answers 201 with the same body | REQ-FLOW-004 |
| no mutation routes | the application exposes no `DELETE`, `PUT` or `PATCH` under `/flows/v1` (405 `FLOW-405-000`) | REQ-FLOW-020 |
- `tests/integration/test_openapi_contract.py` passes for `flows` (the app must be registered first: task 9; run it there).

## Acceptance
`uv run pytest tests/integration/adapters/flows -m integration -q && uv run mypy src && uv run lint-imports`
