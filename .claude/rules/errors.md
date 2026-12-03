---
paths:
  - "src/**"
  - "specs/design/**"
---

# Error handling

## Model
1. `ProblemError(status, code, title, detail)` in `src/core/errors.py`; domains subclass with fixed code in `domains/<domain>/errors.py`.
2. **Permanent code `{DOMAIN}-{HTTP}-{sequence}`** (`TER-404-001`), catalog from section 6 of design spec. Never reuse or change meaning.
3. Services raise application errors, never `HTTPException`; no HTTP statuses beyond the code.

## Translation
4. **Infrastructure errors to application errors** in repository: source timeout/down = `{DOM}-503-NNN`; uniqueness conflict = `{DOM}-409-NNN`. Always `raise ... from exc`.
5. **Global handlers** (`main.py`): `ProblemError`, `RequestValidationError` (422), `HTTPException`, `Exception` (generic 500).
6. Every HTTP error: `application/problem+json` (RFC 9457) with `type`, `title`, `status`, `detail`, `code`, `trace` (= `X-Correlation-ID`). 422s add `errors`, one entry per invalid field.
7. `{status, message, data}` envelope forbidden.

## What never reaches the client
8. Stack traces, driver messages, table/collection/host names, `str(exc)` in `detail`. 500: fixed message plus `trace`.
9. **Concealment:** exists but not visible = **404**; missing permission = **403**. See `security-coding.md`.

## Logging
10. 4xx `INFO` or `WARNING`, no stack; 5xx `ERROR` with stack, **only once**, in global handler (`observability.md`). No log-and-re-raise per layer.

## Tests
11. Every catalog code has a test checking status, `code`, problem shape.
