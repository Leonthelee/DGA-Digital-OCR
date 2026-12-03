# Task 7: HTTP adapter

**Depends on:** 3. **Requirements:** REQ-VIS-010, REQ-VIS-011, REQ-VIS-012. **Operations:** `getVisionAnnotations`.

Rules to read first: `openapi.md`, `api-design.md`, `errors.md`. Model: `src/adapters/ocr/http/` (and `flows` task 8).

## Files under `src/adapters/vision/http/`
- `schemas.py` (Pydantic v2, camelCase aliases): `RegionOut` (field `klass` with alias `class`, `box` of four numbers, `confidence`), `PageAnnotationOut`, `AnnotationsOut` with `jobId`, `state`, `reason`, `nodeVersion`, `nodeContentSha256`, `modelName`, `weightsSha256`, `device`, `resultSha256`, `pages`, `completedAt`; required and nullable exactly as `specs/design/vision/openapi.yaml`; `AnnotationsOut.of(annotations)` maps explicitly (the owner never appears).
- `router.py`: `GET /jobs/{jobId}/annotations`, `operation_id="getVisionAnnotations"`, scope `identity("vision.annotations:read")`, `jobId` a plain string path parameter (a non-UUID reaches the service and answers VIS-404-001), `Cache-Control: no-store`, responses `401, 403, 404, 500, 503` as `PROBLEM_RESPONSE`. The 401 comes from `identity` before anything else (`VIS-401-001`, REQ-VIS-012; the prefix is the one registered for the domain).

## Tests: `tests/integration/adapters/vision/test_http.py` (marker `integration`; the service replaced by a fake through `dependency_overrides`)
| Test | Setup → expectation | REQ |
|---|---|---|
| completed | 200, camelCase body, regions with key `class`, flags, `null` where absent, no `owner` | REQ-VIS-010 |
| states | `pending` (no pages), `notRun`, `failed` with `reason` | REQ-VIS-010 |
| 401 | no token, token without `sub` → `VIS-401-001` | REQ-VIS-012 |
| 404 | the fake raises `AnnotationsNotFoundError` → 404 `VIS-404-001`, problem shape, same body for all three causes | REQ-VIS-011 |
| 503 | `AnnotationRegistryUnavailableError` → 503 `VIS-503-001` with `Retry-After` | REQ-VIS-010 |
| generic | an unknown path → `VIS-404-000`, a `POST` → `VIS-405-000` (after task 8 registers the domain; run there) | REQ-VIS-010 |
- `tests/integration/test_openapi_contract.py` passes for `vision` (after task 8).

## Acceptance
`uv run pytest tests/integration/adapters/vision -m integration -q && uv run mypy src && uv run lint-imports`
