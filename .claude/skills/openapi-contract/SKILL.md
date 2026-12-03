---
name: openapi-contract
description: Rules and procedure for exposing FastAPI endpoints with OpenAPI/Swagger faithful to the contract in specs/design/<domain>/openapi.yaml. Use when creating or modifying routers, schemas or security.
---

# OpenAPI/Swagger endpoints from the contract

Full rules in `.claude/rules/openapi.md`. This skill is the procedure.

## For each contract operation
1. Locate the operation in `specs/design/<domain>/openapi.yaml` (route, method, `operationId`, parameters, body, responses, `security`).
2. Create or adjust the schemas in `adapters/<domain>/http/schemas.py` with the same fields, types and `required`.
3. Declare the route in `adapters/<domain>/http/router.py`:
   ```python
   @router.get(
       "/stations/{code}",
       operation_id="getStation",
       summary="Get a station",
       tags=["stations"],
       description="Returns one station. Required scope: `stations:read`.",
       response_model=StationOut,
       responses={401: PROBLEM_RESPONSE, 403: PROBLEM_RESPONSE, 404: PROBLEM_RESPONSE},
       dependencies=[scopes("stations:read")],
   )
   ```
   `operation_id`, `responses` and scopes come from the contract; they are not invented. `PROBLEM_RESPONSE` and `scopes` come from `src/infrastructure/http/`. The `hello` domain is a complete example.
4. The router calls a service (never a repository) and explicitly maps domain model -> schema.
5. Register the router in `main.py` with prefix `/<domain>/v1` and metadata taken from the contract.

## Check
`uv run pytest tests/integration/test_openapi_contract.py`. If it fails, the diff shows what does not match; fix the code, not the contract.
Also review Swagger at `/<domain>/v1/docs`: endpoints, schemas, lock and scopes.
