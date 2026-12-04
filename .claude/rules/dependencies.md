---
paths:
  - "pyproject.toml"
  - "Dockerfile"
---

# Dependencies

## Approved base and where it may be imported
| Library | Role | Imported only in |
|---|---|---|
| `fastapi` / `starlette` | HTTP framework | `adapters/`, `infrastructure/http/`, `main.py` |
| `pydantic` | HTTP schemas, validation | `adapters/`, `infrastructure/http/schemas.py`, `core/settings.py` |
| `pydantic-settings` | Configuration | `core/settings.py` |
| `python-multipart` | Reads `multipart/form-data` (FastAPI forms and files) | `adapters/` |
| `uvicorn` | Server | Dockerfile and commands |
| `sqlalchemy`, `asyncpg`, `alembic` | Postgres, migrations | `repositories/`, `infrastructure/datasources/` |
| `pyodbc` | SQL Server | `repositories/`, `infrastructure/datasources/` |
| `pymongo` | Mongo (native async API) | `repositories/`, `infrastructure/datasources/` |
| `httpx` | Outgoing HTTP clients | `infrastructure/` (shared client) |
| `pyjwt` | Decoding claims | `infrastructure/security/` |
| `tenacity` | Retries, exponential backoff and jitter | `infrastructure/resilience/` |
| `redis` (asyncio) | Shared cache, locks, counters (`cache` extra) | `infrastructure/cache/` |
| `cachetools` | In-process LRU/TTL, async functions (`cache` extra) | `infrastructure/cache/` |
| `nats-py` | NATS JetStream for queue jobs (`queue` extra) | `infrastructure/messaging/`, `adapters/<domain>/queue/` |
| `pikepdf` | Reads and checks PDFs (structure, signatures, image streams) | `repositories/` |
| `ocrmypdf` | Page analysis (`ocrmypdf.pdfinfo`); the OCR itself runs as its program | `repositories/` |
| `pillow` | Images of the test PDFs; a dependency of pikepdf and OCRmyPDF | `repositories/`, `tests/` |
| `pypdfium2` | Renders pages and extracts text | `repositories/`, `training/` |
| `ultralytics` | YOLO detector, AGPL-3.0 (license follow-up in `specs/design/vision/dependencies.md`); brings `pandas` transitively, never imported (ruff bans it) | `repositories/`, `training/` |
| `torch`, `torchvision` | Inference and training backend; CPU build by default (`cpu` extra), CUDA 12.6 with the `gpu` extra | `repositories/`, `training/` |
| `numpy` | Page arrays | `repositories/`, `training/` |
| `opencv-python-headless` | Image backend of ultralytics without GUI libraries (replaces `opencv-python`; the code never imports `cv2`) | `repositories/`, `training/` |
| `structlog` | Logging | `core/logging.py`, usable in any layer |
| `opentelemetry-*`, `sentry-sdk` | Traces, errors | `infrastructure/`, `main.py` |
| `prometheus-client` | Metrics, `/metrics` endpoint | `infrastructure/http/metrics.py` |

`domains/` imports none except standard library and `structlog`. `core/` imports no frameworks or drivers. Enforced by `lint-imports` (`pyproject.toml`).

## Development tools
`pytest`, `pytest-asyncio`, `pytest-mock`, `pytest-cov`, `testcontainers`, `ruff` (lint **and** format), `mypy`, `import-linter`, `pyyaml`, `jsonref`, `jsonschema`. Manager: **`uv`**.

## Forbidden
| Do not use | Use instead |
|---|---|
| `requests` | `httpx` |
| `motor` (deprecated), Beanie and other ODMs | `pymongo` async |
| `loguru`, `print()` | `structlog` |
| `python-jose` | `pyjwt` |
| `pytz` | `zoneinfo` |
| `black`, `flake8`, `isort` | `ruff` |
| Additional ORMs (Tortoise, Peewee) | `sqlalchemy` |
| `celery`, `rq`, APScheduler, in-container `cron` | Kubernetes `CronJob` (scheduled) or NATS JetStream (queue); see `jobs.md` |
| `pydantic.v1`, `pandas` at runtime | Pydantic v2; ADR if truly needed |

## Adding a dependency
1. Solves what stdlib and base libraries do not; no overlap.
2. Maintained (recent releases), compatible license.
3. Separate PR, decision via `manage_adr`; update this table and layer rule if applicable.

## Versions
4. `pyproject.toml` lower bound (`>=`); `uv.lock` committed, governs installs. Image built from `uv export`.
5. Updates in dedicated PR with full suite; security updates first. `uv audit` or `pip-audit` every pipeline.
6. Python pinned to Dockerfile base image version.
