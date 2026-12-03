---
paths:
  - "src/core/settings.py"
  - ".env.example"
  - "deployment/**"
---

# Configuration

1. **All config in `src/core/settings.py`** (`pydantic-settings`), `APP_` prefix, typed. Nobody else reads `os.environ`.
2. **No credentials in code.** Connection strings, users, passwords, keys via `.env` (local) or Kubernetes `Secret`/`ConfigMap`. Sensitive values `SecretStr`, default empty.
3. `.env` not committed. `.env.example` lists **all** keys, no real values, updated in the PR adding a variable.
4. **Fail fast:** missing variable required by a source the domain uses: app does not start, error names the variable.
5. `get_settings()` cached. Services do not import `settings`; values arrive via constructor.
6. **Grouped settings** (e.g. resilience): nested double-underscore variables `APP_RESILIENCE__<DEPENDENCY>__<NAME>`. Defaults in `core/settings.py`, documented in the matching rule (`resilience.md`).
7. **Names:** `APP_<AREA>_<NAME>` (`APP_MONGO_URL`, `APP_LOG_LEVEL`). Booleans and numbers typed, not strings.
8. **Kubernetes:** non-sensitive in `ConfigMap`, sensitive in `Secret`.
9. No environment branching in domain (`if environment == "prod"`); differences are configuration.
10. Timeouts, retries, pool limits, maximum page size: variables with overridable defaults, no magic numbers.
