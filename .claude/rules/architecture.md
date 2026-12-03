---
paths:
  - "src/**"
  - "pyproject.toml"
  - "specs/implementation/**"
---

# Architecture

Hexagonal, per-domain cut. Domain knows nothing of HTTP or databases.

```
src/
├── main.py            # FastAPI app
├── container.py       # composition root: wires ports to implementations
├── core/              # pure cross-cutting: settings, errors, logging, pure helpers
├── infrastructure/    # datasources/, cache/, security/, http/ (shared HTTP shell), ...
├── domains/<domain>/  # models.py, ports.py, services/ (one use case per file)
├── repositories/<domain>/    # implement data ports (private orm_models.py)
├── adapters/<domain>/        # per-domain only: http/{router.py, schemas.py}, smtp/, other connectors
└── jobs/              # CLI entrypoints orchestrating services
```

**One repository, one or several domains.** Each registered in `DOMAINS` (`src/main.py`) as `DomainRoute(name, error_prefix, router)`, mounted at `/<name>/v1` as **its own FastAPI application**: own OpenAPI/Swagger UI (`/<name>/v1/docs`), contract in `specs/design/<name>/`, error prefix. Health at root (`/healthz/*`, Kubernetes probes) and per domain; `/metrics` root only. `core/`, `infrastructure/` shared; `domains/`, `repositories/`, `adapters/` per domain.

Outside `src/`: `migrations/` (Alembic, Mongo; `migrations.md`), `specs/`, `tests/`, `scripts/`, `deployment/`. Jobs in `src/jobs/` (`jobs.md`); NATS consumers/publishers in `adapters/<domain>/queue/`, connection in `infrastructure/messaging/`.

## Where each thing goes

| Question | Destination |
|---|---|
| Business rule or domain model? | `domains/` |
| Implements data access port? | `repositories/<domain>/` |
| Translates HTTP/external connector ↔ services? | `adapters/<domain>/` |
| Connection/client for external source/service? | `infrastructure/` |
| Cross-cutting, no external dependencies? | `core/` |

`adapters/` holds **only per-domain adapters** (`adapters/<domain>/...`); no `common` folder. Shared HTTP shell in `infrastructure/http/`: correlation/access-log middleware, error handlers (RFC 9457), `require_scopes`, `Problem` schema, health checks, Prometheus metrics. It imports no `domains`, `repositories`, `adapters`; composition root attaches what it needs (e.g. `app.state.readiness_checks`).

## Import contracts (import-linter, in `pyproject.toml`)

1. `core` does not import `domains`, `repositories`, `adapters`, `infrastructure`.
2. `domains` does not import `repositories`, `adapters`, `infrastructure`.
3. `infrastructure` does not import `domains`, `repositories`, `adapters`.
4. `repositories` does not import `adapters`.
5. `adapters` does not import `repositories`: uses services via `container.py`.
6. A domain does not import another domain's `repositories` or `adapters`: uses ports.
7. `jobs` uses services and `container`, not repositories.

`orm_models.py` imported only within its own `repositories/<domain>/`.

## Code rules

- Repositories return **domain models**, never ORM/ODM models or raw documents.
- `schemas.py` (HTTP DTOs) in `adapters/<domain>/http/`; router maps service → schema explicitly.
- Services get ports via constructor; never open connections or read `settings`.
- No Mongo `_id` or autoincrement ids in API: business keys only.
- No stack trace or database error reaches client: log it, return `application/problem+json`.
- Mongo, Postgres, SQL Server coexist: datasource in `infrastructure/datasources/`, implementation in `repositories/<domain>/`.
