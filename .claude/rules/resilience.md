---
paths:
  - "src/repositories/**"
  - "src/infrastructure/**"
  - "src/core/settings.py"
  - "src/adapters/**"
---

# Resilience

## Configuration
1. Every value here is a setting in `core/settings.py` (`ResilienceSettings`), never a number in code. Defaults below; override per environment and dependency: `APP_RESILIENCE__<DEPENDENCY>__<NAME>` (e.g. `APP_RESILIENCE__SQLSERVER__READ_TIMEOUT_SECONDS=90`). Dependencies: `HTTP`, `MONGO`, `POSTGRES`, `SQLSERVER`, `REDIS`. Names: `CONNECT_TIMEOUT_SECONDS`, `READ_TIMEOUT_SECONDS`, `TOTAL_TIMEOUT_SECONDS`, `RETRY_MAX_ATTEMPTS`, `RETRY_INITIAL_WAIT_SECONDS`, `RETRY_WAIT_MULTIPLIER`, `RETRY_MAX_WAIT_SECONDS`, `BREAKER_FAILURE_THRESHOLD`, `BREAKER_RESET_SECONDS`, `MAX_CONCURRENCY`.
2. Validated at startup: value <= 0, total < connect timeout, or max retry wait < initial wait aborts startup with a clear error. No "unlimited".
3. Overrides live in the Kubernetes `ConfigMap`; no code change.

## Defaults
| Dependency | Connect | Read / query | Total |
|---|---|---|---|
| `http` (another service) | 5 s | 30 s | 60 s |
| `mongo` | 10 s | 30 s (`maxTimeMS`) | 60 s |
| `postgres` | 10 s | 30 s (`statement_timeout`) | 60 s |
| `sqlserver` (legacy, slow) | 15 s | 60 s | 90 s |
| `redis` (cache) | 1 s | 0.25 s | 1 s |
| Readiness, per check | n/a | 5 s (`APP_READINESS_TIMEOUT_SECONDS`) | 5 s |

| Setting | Default |
|---|---|
| Retries (`RETRY_MAX_ATTEMPTS`) | 3 attempts (1 = no retry); `redis`: 1 |
| Backoff | initial wait 0.5 s, multiplier 2, maximum wait 30 s, jitter |
| Circuit breaker | opens after 5 consecutive failures; retries after 30 s |
| Bulkhead (`MAX_CONCURRENCY`) | 20 simultaneous calls per dependency (SQL Server: sized to its pool) |
| Request deadline (`APP_RESILIENCE__REQUEST_DEADLINE_SECONDS`) | 55 s |

## Timeouts and the request deadline
4. Every outbound call has a timeout; separate connect/read/total where supported (`httpx.Timeout`, driver options, `asyncio.timeout`).
5. Nesting: dependency call < request deadline < KrakenD timeout (else the gateway cuts first, no RFC 9457 error).
6. Propagate the deadline: set a total deadline on request entry; each call uses `min(its own timeout, time left)`. Exceeded: answer `504` with own error code, stop work. Delegated calls get the remaining time.

## Retries
7. Retry only idempotent operations (`GET`, `PUT`, `DELETE`, reads, writes with idempotency key) and only transient failures: network errors, timeouts, `502`, `503`, `504`. Never `4xx`, validation or business errors.
8. Exponential backoff with jitter, bounded by `RETRY_MAX_ATTEMPTS` and `RETRY_MAX_WAIT_SECONDS`; respect `Retry-After`.
9. Only one layer retries (repository or client, never stacked).
10. Library `tenacity` (async decorator, see `patterns.md`) in `infrastructure/resilience/`; domain never imports it.

## Failing fast and containing failures
11. Circuit breaker per dependency: after `BREAKER_FAILURE_THRESHOLD` consecutive failures calls fail immediately (`503`) for `BREAKER_RESET_SECONDS`, then a trial call decides closing. Library chosen by ADR (`manage_adr`) after maintenance check; a small tested in-house breaker is acceptable.
12. Bulkhead: at most `MAX_CONCURRENCY` simultaneous calls per dependency (`asyncio.Semaphore` / `anyio.CapacityLimiter`).
13. Degradation declared in the design spec: stale cached data, partial response or `503`. Nothing degrades silently.
14. Load protection: limit in-flight requests per pod; beyond it answer `429` or `503` with `Retry-After`, no unbounded queueing.

## Lifecycle
15. Graceful shutdown: on `SIGTERM` readiness turns not-ready, in-flight requests finish within `terminationGracePeriodSeconds`, then close pools and clients.
16. Startup: not ready until critical dependencies answer (`observability.md`); a non-critical dependency down does not stop the app.
17. Retryable `POST` accepts `Idempotency-Key` (`api-design.md`).
18. Kubernetes: `requests` and `limits` for CPU and memory, `PodDisruptionBudget`, at least 2 replicas in production.

## Observability and tests
19. Metrics: retries, breaker state, timeouts, load rejections; low-cardinality labels (dependency name, not ids).
20. Failure tests per dependency: timeout, down, slow response; verify error code, degradation, no internal detail leaked. Test settings (defaults, environment override, validation).
