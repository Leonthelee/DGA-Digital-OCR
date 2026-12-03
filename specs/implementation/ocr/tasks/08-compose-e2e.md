# Task 8: local stack, e2e tests and CI

**Depends on:** 7. **Requirements:** REQ-OCR-001, REQ-OCR-015 and every operation end to end. **Operations:** `createOcrJob`, `getOcrJob`, `getOcrJobResult`.

## Files
- `docker-compose.yml`: exactly `specs/design/ocr/local-environment.md`: `app` (build, `8006:80`, depends on `postgres` and `clamav`, healthcheck on liveness), `postgres` (`postgres:16.4`, `5433:5432`, `pg_isready -U ocr`), `clamav` (`clamav/clamav:1.4`, `3311:3310`, `clamdcheck.sh`); migrations are run by the e2e setup (`tests/e2e/conftest.py`), never by the app; the work folder is a `tmpfs` with a size limit.
- `Dockerfile` target `test`: runtime image plus dev dependencies and `tests/`, to run the `ocr_tools` tests with the real programs.
- `tests/e2e/ocr/test_jobs.py` (marker `e2e`, against `http://localhost:8006`): the smoke checks of `local-environment.md` and one test per documented error of each operation (401, 404, 409, 413, 415, 422-001 to 422-007), the owner/stranger rule, `Repr-Digest` of the result, and a rejected 1-bit scan.
- `.github/workflows/ci.yml`: lint, types, layers, unit and integration tests, design and traceability checks, `pip-audit`, the `ocr_tools` tests in the test image and the e2e suite on the compose stack; `scripts/check_rules.py` reads this file.
- `deployment/`: not written. The target cluster is a follow-up before production (`specs/design/ocr/dependencies.md`); the inherited manifests named another service and internal infrastructure, so they were removed.

## Acceptance
`docker compose config -q && uv run python scripts/check_rules.py`, then `docker compose up -d --wait && uv run pytest tests/e2e -m e2e -q && docker compose down -v`, and `docker build --target test -t ocr-test . && docker run --rm ocr-test pytest -m ocr_tools -q`.
