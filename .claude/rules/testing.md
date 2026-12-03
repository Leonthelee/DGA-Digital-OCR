---
paths:
  - "tests/**"
---

# Testing

Three levels. Every design requirement has at least one test marked `@pytest.mark.req("REQ-XXX-NNN")`.

| Level | Folder | Tests | Dependencies |
|---|---|---|---|
| Unit | `tests/unit/` | Services in `domains/`, helpers in `core/` | Port mocks; no network or databases |
| Integration | `tests/integration/` | Repositories on real database; routers with `TestClient` | Real databases in containers (`testcontainers`) |
| E2E | `tests/e2e/` | Full app over HTTP, as client | Running app, real databases |

## Rules

1. **Unit:** every use case in `domains/<domain>/services/`: happy paths, edge cases, errors. Verify results; mocks only for interactions (e.g. email sent).
2. **Integration:** every repository on its real database (Mongo, Postgres, SQL Server): domain-model mapping, filters, pagination, errors. Routers with services isolated: status, schemas, RFC 9457 errors.
3. **E2E:** every contract endpoint: one successful flow plus documented errors (401, 403, 404, 422...), seeded data.
4. **Contract:** `tests/integration/test_openapi_contract.py` mandatory, never skipped.
5. **Security:** each protected operation: no token (401), no scope (403), valid scope.
6. Mark levels (`@pytest.mark.integration`, `@pytest.mark.e2e`) so only `unit/` runs on every save.
7. Verify each task with `codegraph affected <files>`; full suite when a work block closes.
8. Never lower coverage or disable tests to "make a check pass": fix code or escalate spec ambiguity.
9. No fakes/factories initially: each test defines own mocks. Extract to `tests/fakes/` or `tests/factories/` only on real repetition.
