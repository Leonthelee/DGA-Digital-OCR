---
paths:
  - "src/infrastructure/http/**"
  - "src/core/logging.py"
  - "src/jobs/**"
  - "deployment/**"
---

# Logging and observability

## Logging
1. `structlog` configured once at startup (`src/core/logging.py`). JSON to stdout, never files. `print()` and other loggers (`loguru`) forbidden.
2. Level via `APP_LOG_LEVEL` (`INFO` default). `DEBUG` only locally.

| Level | When |
|---|---|
| `DEBUG` | Diagnostic detail; never in production |
| `INFO` | Summary of each request and relevant business events |
| `WARNING` | Recoverable situation: retry, anomalous 4xx, skipped document |
| `ERROR` | Failed operation (5xx), with stack |
| `CRITICAL` | The service cannot operate |

3. **Every line:** `timestamp` (ISO 8601 UTC), `level`, `event`, `service`, `version`, `environment`, `correlation_id`. Request-scoped lines add `domain` (domain the request was mounted under). With OpenTelemetry: `trace_id`, `span_id`.
4. `event` = short `snake_case` constant (`station_not_found`). Data as fields (`logger.info("station_not_found", code=code)`), never f-strings.
5. **One `INFO` line per request**, on completion: `method`, `route` (template `/stations/{code}`, not URL with ids), `status`, `duration_ms`, `subject` (actor id, no personal data). Health checks at `DEBUG`.
6. Exceptions: `logger.exception(...)` or `exc_info=True` only at `ERROR`, **once per incident** in the global handler; never log-and-reraise per layer.
7. **Never log:** tokens, passwords, secrets, connection strings, full request/response bodies, unmasked personal data (RUT, email, phone, names). 4xx carry no stack.
8. **Audit:** operations writing data or reading personal data emit `audit_<action>` with `subject`, resource, outcome (no personal data).
9. **Jobs:** all lines of a run include `job` and `run_id`.

## Correlation
10. Middleware `infrastructure/http/middleware.py` reads `X-Correlation-ID` or generates `uuid4`, stores in `contextvars`, returns it in response and in the `trace` field of RFC 9457 errors.
11. Outgoing `httpx` calls propagate `X-Correlation-ID`.

## Traces and metrics
12. **OpenTelemetry** for FastAPI, SQLAlchemy, PyMongo, httpx; OTLP exporter via `APP_OTEL_EXPORTER_OTLP_ENDPOINT`; empty = no export.
13. Manual spans only in relevant business use cases.
14. **Prometheus** (`prometheus-client`) at `GET /metrics` (application root, shared by all domains) (`infrastructure/http/metrics.py`): `http_requests_total{method,route,status}`, `http_request_duration_seconds{method,route}`. Low cardinality: `route` = template with domain prefix (`/stations/v1/stations/{code}`) or `unmatched`, never real URL, ids or names. Business metrics: same registry and label rules.
15. `/metrics` for Prometheus scraping **inside the cluster**: no token, outside OpenAPI contract (`include_in_schema=False`), **not routed in KrakenD**. One uvicorn worker per pod (`prometheus_client` registry per process; scale by pods).

## Health
16. `/healthz/liveness`: process alive, no dependency checks. `/healthz/readiness`: runs checks from `container.get_readiness_checks()` (one ping per critical datasource, timeout `APP_READINESS_TIMEOUT_SECONDS`); 200 or 503 with `{status, checks: {name: ok|failed}}`. Never returns error details, hosts or connection strings. Each new datasource registers its check. Both public, outside the contract.

## Sentry
17. Only 5xx and unexpected errors; `send_default_pii=False`, personal data scrubbed before sending.

## Tests
18. Log text untested, except audit events and `correlation_id` in responses and errors.
