# Load Test Evidence (`tests/load`)

## Test Setup
- **Tool:** Locust 2.48.0 (`ZoranPandovski/awesome-testing-tools` -> Load Testing Tools)
- **Target:** `tests/load/harness_server.py` (in-process hexagonal harness running real FastAPI `src.main.create_app()`, `MetricsMiddleware`, `CorrelationAndAccessLogMiddleware`, `JobUploadRoute`, `DiskWorkFiles`, `PikepdfInspector`, domain use cases, and worker pool with `ocr_max_running_jobs=4`; simulating only Postgres, ClamAV, OCRmyPDF, and veraPDF).
- **Workload:** 16 concurrent users, spawn rate `4/s`, duration `60s` (`2026-12-04T00:16:32Z` to `00:17:32Z`).
- **Smoke run prior to saturation:** 1 user, `15s` -> `58` requests, `0` failures (`4.14 req/s`).

## Saturation Run Results (`load_test_stats.csv`)

| Endpoint / Scenario | Requests | Failures | Avg (ms) | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) | RPS |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `POST /ocr/v1/jobs` | 318 | 0 | 28.5 | 26 | 42 | 52 | 237 | 5.34 |
| `POST /ocr/v1/jobs (idempotent)` | 132 | 0 | 27.3 | 25 | 43 | 50 | 64 | 2.22 |
| `POST /ocr/v1/jobs (idempotent replay)` | 132 | 0 | 5.0 | 3 | 7 | 18 | 237 | 2.22 |
| `POST /ocr/v1/jobs (422 bad hash)` | 73 | 0 | 8.8 | 7 | 14 | 77 | 77 | 1.23 |
| `POST /ocr/v1/jobs (401 no auth)` | 73 | 0 | 1.6 | 1 | 3 | 3 | 3 | 1.23 |
| `GET /ocr/v1/jobs/[jobId]` | 2653 | 0 | 3.6 | 3 | 6 | 11 | 47 | 44.59 |
| `GET /ocr/v1/jobs/[jobId]/results` | 306 | 0 | 4.1 | 4 | 7 | 14 | 30 | 5.14 |
| `GET /ocr/v1/healthz/readiness` | 76 | 2 | 7.2 | 5 | 25 | 48 | 48 | 1.28 |
| **Aggregated** | **3763** | **2** | **6.8** | **4** | **29** | **42** | **237** | **63.24** |

## Prometheus `/metrics` Counters (`metrics_snapshot.txt`, smoke + load combined)
- `POST /ocr/v1/jobs` `202`: `612`
- `POST /ocr/v1/jobs` `422`: `77`
- `POST /ocr/v1/jobs` `401`: `77`
- `GET /ocr/v1/jobs/{jobId}` `200`: `2709`
- `GET /ocr/v1/jobs/{jobId}/results` `200`: `320`
- `GET /ocr/v1/healthz/readiness` `200`: `79`, `503`: `2`

## Concurrency Finding
- The 2 failures (`0.05%`) occurred on concurrent `GET /ocr/v1/healthz/readiness` calls at `2026-12-04T00:16:35Z`.
- Root cause: `DiskWorkFiles.check_writable()` (`src/repositories/ocr/disk_work_files.py`) writes and unlinks a single shared `.ready` file path, causing `PermissionError` / `FileNotFoundError` when two readiness probes overlap.

## Reproduction Commands
```bash
uv run python tests/load/harness_server.py
uv run --with locust --with pyjwt --with pillow locust -f tests/load/locustfile.py --host http://127.0.0.1:8006 --headless -u 16 -r 4 -t 60s
```
