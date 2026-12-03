---
paths:
  - "src/infrastructure/cache/**"
  - "src/repositories/**"
---

# Cache (in-memory LRU and Redis)

## When to cache
1. Only with measured need (latency or source load) and stale-tolerant data; justify in the design spec with acceptable TTL. Never "just in case".
2. Default: nothing cached. Measure, then choose the level.

## Where it lives
3. In `infrastructure/cache/`. Services don't know it: **decorate the repository** (`CachedStationRepository` wraps `DgaStationRepository`), assembled in `container.py`. Fine-grained control: a `Cache` port in the domain.
4. Routers don't cache business data. `Cache-Control`/`ETag` only if the contract declares them.

## Common rules
5. **Mandatory TTL** on every entry, configurable in `core/settings.py`; no expiry is forbidden.
6. **Bounded size:** max entries (LRU) or bytes.
7. **Keys:** `{service}:{domain}:{version}:{resource}:{id}[:{variant}]` (version enables invalidating all on format change). One key-builder function per resource.
8. If the response depends on the `Principal` (scope, territory, role), the key includes that variant or it is not cached; never serve one actor's result to another.
9. **Not cached:** personal data, secrets, error responses. "Not found" only with a short, explicit TTL.
10. **Invalidation** defined in the spec (TTL, event or job); writes affecting a cached datum invalidate it.
11. **Stampede:** on concurrent miss one request reloads (single-flight per key), others wait.
12. **A cache failure never causes a 5xx.** Redis not responding: read from source, log `WARNING` (`cache_unavailable`), continue. Short configurable cache timeouts (tens of milliseconds).

## In-process LRU
13. **`functools.lru_cache`** only for **pure, synchronous** functions with hashable arguments (`get_settings()`, parsing, static tables). Forbidden on `async` functions (caches the coroutine) and methods with mutable `self`.
14. For expiry or `async`: **`cachetools`** (`TTLCache`/`LRUCache`) behind an async lock, in `infrastructure/cache/`.
15. **Per process** (each worker and pod has its own copy): for small, nearly static data, not shared state or cross-replica coherence.

## Redis
16. **`redis` (redis-py) asyncio API**, one client per process created in the `lifespan`, closed on shutdown; no per-request connections.
17. Use for cache shared across replicas, distributed locks, counters (rate limit). Not a database: nothing that cannot be rebuilt from its source.
18. **JSON serialization**; `pickle` forbidden. Small values (configurable limit); no whole large collections.
19. Connection via configuration (`APP_REDIS_URL`, `SecretStr`) with `socket_timeout` and `socket_connect_timeout`. Key prefix avoids collisions with other services.
20. `KEYS` and `FLUSHALL`/`FLUSHDB` forbidden in application code: use `SCAN` with prefix; mass invalidation by bumping key version.
21. No sensitive data in Redis; exception requires an ADR.

## Observability and tests
22. Hit, miss, eviction metrics per resource (low-cardinality labels). Each cache operation logs `cache_hit` or `cache_miss` at `DEBUG`.
23. **Unit:** repository decorator with in-memory cache and simulated repository (hit, miss, expiry, invalidation). **Integration:** real client against Redis container (`testcontainers`). Test Redis down too.
