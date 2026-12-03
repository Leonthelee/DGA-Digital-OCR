---
paths:
  - "src/adapters/**"
  - "src/infrastructure/http/**"
  - "specs/design/**"
  - "specs/implementation/**"
---

# API design

Applies to contract (`specs/design/<domain>/openapi.yaml`) and code.

## Resources and paths
1. **Plural nouns**: `/stations`, `/basins`, `/greetings`; one resource = collection + key: `/stations/{code}`.
2. **No verbs in paths.** Non-CRUD action = noun sub-resource: `POST /proceedings/{id}/cancellations`, not `/proceedings/{id}/cancel`.
3. **Never hyphens** (`-`) in paths, domain prefix or query names; no `kebab-case`, `snake_case`, `camelCase` for compounds (rule 4).
4. **No compound words; general to particular**, nested: `/rights/water/{code}` (not `/waterRights`, `/water_rights`, `/water-rights`), `/basins/{code}/aquifers`, `/rights/water/surface`. Max two levels after the collection.
5. **English only**, lowercase, ASCII letters and digits in segments.
6. Prefix `/<domain>/v1`, `<domain>` one word (`configuration`, not `business-configuration`).
7. Platform endpoints: `/healthz/liveness`, `/healthz/readiness`, `/metrics`. Health at root and under each domain prefix (`/<domain>/v1/healthz/liveness`); `/metrics` only at root.

## Query parameters
8. Single lowercase words: `page`, `size`, `sort`, `status`. Two-word filter: dot, general to particular: `basin.code`, `period.from`.
9. `page` (from 1), `size` (default 50, maximum 200). `sort=code:asc,name:desc` (colon, no leading `-`).
10. Dates/times ISO 8601 UTC (`2026-11-02T13:00:00Z`).

## HTTP methods
11. Respect method semantics:

| Method | Use | Safe | Idempotent | Success |
|---|---|---|---|---|
| `GET` | Read | yes | yes | `200` |
| `POST` | Create, or non-idempotent action | no | no | `201` with `Location`, or `202` if async |
| `PUT` | Full replace | no | yes | `200` or `204` |
| `PATCH` | Partial change | no | not guaranteed | `200` |
| `DELETE` | Remove | no | yes | `204` |

12. `GET` never changes state. Idempotent retries harmless. Retryable `POST` accepts `Idempotency-Key` header, returns original result for repeated key.
13. Updates may support `ETag` and `If-Match` (`412` on mismatch) when design spec asks.

## Status and error codes
14. **One error code per distinct failure cause**: `{DOMAIN}-{HTTP}-{sequence}` (`HEL-404-001`, `HEL-404-002`). One code never serves two causes; one cause never has two codes; one status may carry many. Catalog in design spec (`errors.md`); every code has a test.
15. **Most specific status:**

| Status | When |
|---|---|
| `400` | Unparseable request (invalid JSON, wrong envelope types) |
| `401` | No, invalid or expired token |
| `403` | Authenticated, not allowed (missing scope or role) |
| `404` | Resource missing, or must not be revealed |
| `405` | Method not allowed on path |
| `409` | State conflict (duplicate key, invalid transition) |
| `412` | Precondition failed (`If-Match`) |
| `413` | Payload too large |
| `415` | Unsupported media type |
| `422` | Well formed, field or business rule invalid |
| `429` | Rate limit (`Retry-After`) |
| `500` | Unexpected failure |
| `502` | Dependency answered badly |
| `503` | Service/critical dependency unavailable (`Retry-After` when known) |
| `504` | Dependency timed out |

16. Errors: `application/problem+json` (RFC 9457); see `errors.md`.

## Representations
17. Bodies `application/json`. Collections: `{items, size, page, pages, total}`.
18. Field names follow the contract. Prefer single words and nesting (`party: {id}`); a DGA contract's compound `camelCase` name wins. Never hyphens.
19. Business keys, never database ids, identify resources.

## Versioning
20. Version in path (`/v1`). Breaking change = `/v2`; both coexist until `/v1` retired. Deprecated: `deprecated: true` plus `Deprecation` and `Sunset` headers.
21. **Breaking**: removing/renaming a path, parameter or field; optional parameter made required; narrowed type; removed response or error code. Adding optional fields, endpoints or codes is not.
