---
paths:
  - "docker-compose.yml"
  - "deployment/**"
  - "Dockerfile"
  - ".github/workflows/**"
  - "release.ini"
  - ".pre-commit-config.yaml"
---

# Containers and deployment

> Adapted from the DGA standard for this service, which lives in its own GitHub repository.

## Container
1. Base image `python:3.13-slim-bookworm` (`BASE_IMAGE`), plus Tesseract with Spanish data, Ghostscript, a Java runtime and veraPDF (copied from the official `verapdf/cli` image). Runs on **port 80** as user `10001`; `Dockerfile` copies `src/` and `migrations/` (no host volumes).
2. Server: `uvicorn src.main:app --host 0.0.0.0 --port 80 --no-server-header`.
3. Dependencies from `requirements.txt` via `uv export --no-dev --no-hashes` (see `dependencies.md`).
4. Target `test` of the `Dockerfile` adds the test tools, to run the `ocr_tools` tests against the real programs.

## Local (Docker Desktop)
5. `docker-compose.yml` implements `specs/design/ocr/local-environment.md` (same services, host ports, `depends_on`, healthchecks; `app` has `build:`). `check_rules.py` verifies it. Credentials are local throwaways, never real ones.
6. Migrations run as their own step (`alembic -c migrations/postgres/alembic.ini -x url=... upgrade head`), never at startup (`migrations.md`).

## Kubernetes
7. Probes: liveness `/healthz/liveness`, readiness `/healthz/readiness`. The work folder is an `emptyDir` with a `sizeLimit`; one replica while the work files live on the pod's disk.
8. Manifests are pending: the target cluster is a follow-up before production (`specs/design/ocr/dependencies.md`).

## Pipeline (`.github/workflows/ci.yml`)
9. `checks`: ruff, mypy, `lint-imports`, design, traceability and rules checks, unit and integration tests, `pip-audit`. `ocr-tools`: builds the `test` image and runs the `ocr_tools` tests in it.
10. Service accessible only through KrakenD (see `security-coding.md`).