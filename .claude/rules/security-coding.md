---
paths:
  - "src/**"
---

# Security in code

## Authentication and authorization (inherited from the DGA standard)
1. **KrakenD validates the token** (JWKS signature, issuer, audience, validity, per-route scopes). API does **not** verify signature: decodes claims, builds `Principal`, validates scopes and scope rules.
2. **Service reachable only through KrakenD.** Any route bypassing the gateway forbidden (no signature check).
3. `Principal` (`partyId`, `rut`, `dgaRoles`, `dgaRegion`, `scopes`): pure dataclass in `src/core/security.py`, built at one point (`infrastructure/security/`). Other code receives it, never decodes tokens.
4. Scopes per operation via `Security(...)` per contract. **Scope rules** (citizen vs official, territory) apply in domain service using `Principal`, not router.
5. Public only: `/healthz/liveness`, `/healthz/readiness`, `/metrics`. `/metrics` cluster-internal (Prometheus scrape): not in contract, not routed in KrakenD.

## Input
6. Validate all input with Pydantic: types, ranges, `max_length`, patterns, maximum list size. Input schemas `extra="forbid"`.
7. Maximum body size set on server. Validate identifier format before repository.
8. Client filters/sorts mapped via allowlist; never pass field names or database operators as received.
9. Queries always parameterized (see `data-access.md`). No `eval`, `exec`, unsafe deserialization (`pickle`).

## Secrets and personal data
10. No secret, password, token or connection string in code, logs, errors or responses. Read from `.env` or Kubernetes Secret, typed `SecretStr`.
11. **Personal data** (RUT, email, phone, names): not in logs or URLs; masked if recorded; responses return only what contract defines.
12. `.env` never committed; `.env.example` no real values.

## Network and clients
13. Outgoing HTTP clients call only configured hosts (no URLs from user input: SSRF), bounded timeout and retries.
14. CORS only explicit origins, never `*` with credentials.
15. Server runs `--no-server-header`; gateway applies HTTP security headers.

## Verification
16. `ruff` with `S` (bandit) rules in CI. Dependency audit (`uv audit` or `pip-audit`) every pipeline.
17. Every protected operation tests 401 (no token), 403 (no scope), concealment 404 where applicable.
