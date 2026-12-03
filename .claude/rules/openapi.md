---
paths:
  - "src/adapters/**"
  - "src/infrastructure/http/**"
  - "specs/design/**"
  - "specs/implementation/**"
---

# OpenAPI and Swagger

`specs/design/<domain>/openapi.yaml` (OpenAPI 3.1) is the **source of truth**; generated `/openapi.json` and Swagger UI must match.

## Mandatory rules

1. **Exactly the contract's endpoints.** Never add, rename or remove routes, methods, parameters or `operationId`; code adapts.
2. **Each operation** declares `operation_id` (= contract), `summary`/`description`, `tags`, `response_model`, `responses` (all contract codes), default `status_code`.
3. **Pydantic schemas** in `adapters/<domain>/http/schemas.py` match contract schemas (field names, types, `required`); fix in code.
4. **Swagger UI** `/<domain>/v1/docs`, JSON `/<domain>/v1/openapi.json`. One application, contract and Swagger per domain. `title`, `version`, `description` from the contract.
5. **Security:** declare `securitySchemes` and per-operation scopes on every route with `scopes("<scope>")` (`infrastructure/http/security.py`, uses `Security(...)`). HTTP Bearer lists no scopes: state scope in `description`. Only `/healthz/liveness`, `/healthz/readiness`, `/metrics` are public and outside the contract (`/metrics` also `include_in_schema=False`).
6. **Conformance:** `tests/integration/test_openapi_contract.py` compares `app.openapi()` with every contract in `specs/design/` (routes, methods, `operationId`, parameters, response codes, schema shape). Failing = not ready.
7. **Never edit contracts from code.** Change = design spec change: review, regenerate implementation spec.

## Conventions inherited from the DGA standard

- English plural routes prefixed `/<domain>/v1`; `operationId` `camelCase` with verb (`listStations`). Rules: `api-design.md`.
- Errors only `application/problem+json` (RFC 9457), code `{DOMAIN}-{HTTP}-{sequence}`; never `{status, message, data}`.
- Collections `{items, size, page, pages, total}`.
- Validity periods: `Period` schema (`from`, `to`; `to: null` = current).
- KrakenD handles perimeter security; API decodes claims, validates scopes, applies scope rules (404 to hide existence, 403 if permission missing); 401/403 also RFC 9457.
