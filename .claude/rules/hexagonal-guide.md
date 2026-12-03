---
paths:
  - "src/**"
  - "specs/implementation/**"
---

# How to use this architecture (adapted hexagonal)

## What "adapted" means
Domain defines ports; adapters implement; dependencies point inward.

| Classic | Here |
|---|---|
| One `adapters/` | **Driving** (HTTP, SMTP, jobs) in `adapters/`; **driven** data in `repositories/`; connections/clients in `infrastructure/` |
| Layers only | **Mirrored by domain:** `domains/x`, `repositories/x`, `adapters/x` |
| Pure domain, any style | Frozen dataclasses (no Pydantic/framework); Pydantic only in `adapters/`, `core/settings.py` |

Wiring only in `src/container.py`.

```
adapters/<domain>/http ──► domains/<domain> ◄── repositories/<domain> ──► infrastructure/datasources
   (driving)               (models, ports,            (driven: implement ports)      (connections)
                            services)
                         core/ is importable by every layer (settings, errors, logging, Principal)
```

## Add an endpoint: the 9 steps
1. **Design spec:** `REQ-<DOM>-NNN` in `specs/design/<domain>/requirements.md`; operation in `openapi.yaml`.
2. **Implementation spec:** `specs/implementation/<domain>/` (skill `sdd-design-to-impl`).
3. **Model and port:** `domains/<domain>/models.py`, `ports.py`. Port only if something external is needed.
4. **Service + unit tests:** `domains/<domain>/services/<use_case>.py` (one `execute`); mocked port.
5. **Repository + integration tests:** `repositories/<domain>/<source>.py`, real database, returns domain models.
6. **Schemas and router:** `adapters/<domain>/http/schemas.py`, `router.py` (calls service, maps domain → schema).
7. **Wire it:** service factory in `container.py`; `DomainRoute(name, error_prefix, router)` in `DOMAINS` in `main.py`.
8. **E2E tests:** full HTTP flow incl. 401, 403, documented errors.
9. **Verify:** lint, types, `lint-imports`, all test levels, contract conformance, traceability (`sdd-verify`).

## Where does it go?
| Situation | Answer |
|---|---|
| Business rule | Service in `domains/<domain>/services/` |
| Combine two sources | Service receives two ports; a repository never calls another |
| Other domain **same repository** | Port in consumer domain; thin wrapper in `repositories/<consumer>/` taking other domain's service by constructor; wire in `container.py` |
| Domain **in another repository** | Port in consumer domain; HTTP client in `repositories/<consumer>/` (timeouts, retries, breaker per `resilience.md`; propagate `X-Correlation-ID`) |
| Translate legacy names (Spanish, other casing) | Repository mapper only |
| Pick source by configuration | `container.py` |
| Shared HTTP shell (middleware, error handlers, auth dependency, health, metrics, `Problem` schema) | `infrastructure/http/`; `adapters/` only per-domain |
| Current user | Router gets `Principal` from `require_scopes`, passes what service needs |
| Scope/territory rule | Service, using `Principal` data |
| Cache | Repository decorator in `infrastructure/cache/`, wired in `container.py` |
| New external client (HTTP, queue, storage) | `infrastructure/` plus domain port if needed |
| Background task or CLI | `jobs/`, using services |

## Reference example
Domain `hello` = minimal complete slice: `specs/design/hello/`, `specs/implementation/hello/`, `src/domains/hello/`, `src/repositories/hello/`, `src/adapters/hello/http/`, tests per level. Copy its shape; delete when real domains exist.

## What not to do
- Do not import `fastapi`, `pydantic`, drivers or `httpx` in `domains/` or `core/`.
- Do not return ORM models or raw documents from a repository.
- Do not call a repository from a router.
- Do not put business logic in a router, repository or `container.py`.
